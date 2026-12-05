@TestOn('vm')
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:isolate';

import 'package:flutter_test/flutter_test.dart';
import 'package:path/path.dart' as p;
import 'package:qfli_dart/portable_dart_runtime.dart';
import 'package:tom_d4rt/d4rt.dart';

const _limit = Duration(seconds: 10);

class _Operations extends PortableDartRuntimeTestOperations {
  Future<String> Function(String)? resolve;
  Future<Directory> Function()? create;
  Future<void> Function(Directory)? remove;
  InterpretedIsolateSupervisorHost Function(SendPort)? supervisor;
  Future<void> Function(InterpretedIsolateSupervisorHost)? stop;
  final scratches = <Directory>[];
  final ports = <ReceivePort>[];
  final hosts = <InterpretedIsolateSupervisorHost>[];
  int resolutions = 0;
  int creations = 0;
  int deletions = 0;
  int stops = 0;

  @override
  Future<String> resolveProjectPath(String path) {
    resolutions++;
    return resolve?.call(path) ?? super.resolveProjectPath(path);
  }

  @override
  Future<Directory> createScratch() async {
    creations++;
    final scratch = await (create?.call() ?? super.createScratch());
    scratches.add(scratch);
    return scratch;
  }

  @override
  Future<void> deleteScratch(Directory scratch) {
    deletions++;
    return remove?.call(scratch) ?? super.deleteScratch(scratch);
  }

  @override
  ReceivePort createMessagePort() {
    final port = super.createMessagePort();
    ports.add(port);
    return port;
  }

  @override
  InterpretedIsolateSupervisorHost createSupervisor(SendPort output) {
    final host = supervisor?.call(output) ?? super.createSupervisor(output);
    hosts.add(host);
    return host;
  }

  @override
  Future<void> stopSupervisor(InterpretedIsolateSupervisorHost host) {
    stops++;
    return stop?.call(host) ?? super.stopSupervisor(host);
  }

  Future<void> releaseTestOwners() async {
    // Call the actual supervisor even when its injected stop operation failed.
    for (final host in hosts) {
      await host.stop().timeout(_limit);
    }
    for (final port in ports) {
      port.close();
    }
    for (final scratch in scratches) {
      if (await scratch.exists()) await scratch.delete(recursive: true);
    }
  }
}

class _FailingSpawnHost extends InterpretedIsolateSupervisorHost {
  _FailingSpawnHost(SendPort output, this.failure)
    : super(orderedExitPort: output, unhandledErrorPort: output);

  final IsolateSpawnException failure;

  @override
  Future<Isolate> spawn<T>(
    void Function(T) entryPoint,
    T message, {
    bool paused = false,
    bool errorsAreFatal = true,
    SendPort? onExit,
    SendPort? onError,
    String? debugName,
  }) => Future<Isolate>.error(failure);
}

void main() {
  late Directory project;
  late _Operations operations;

  setUp(() async {
    project = await Directory.systemTemp.createTemp('qfli_controlled_test_');
    operations = _Operations();
  });

  tearDown(() async {
    await operations.releaseTestOwners();
    if (await project.exists()) await project.delete(recursive: true);
  });

  PortableDartHandle start(
    String source, {
    List<String> argv = const [],
    List<int>? stdinBytes,
  }) => runWithPortableDartRuntimeOperationsForTesting(
    operations,
    () => startPortableDartControlled(
      packages: {
        'test': {'main.dart': source},
      },
      entryUri: 'package:test/main.dart',
      projectPath: project.path,
      argv: argv,
      stdinBytes: stdinBytes,
    ),
  );

  Future<PortableDartRun> legacy(String source) =>
      runWithPortableDartRuntimeOperationsForTesting(
        operations,
        () => startPortableDart(
          packages: {
            'test': {'main.dart': source},
          },
          entryUri: 'package:test/main.dart',
          projectPath: project.path,
        ),
      );

  Future<({int code, List<String> output, List<String> errors})> collect(
    PortableDartRun run,
  ) async {
    final output = run.stdout.toList();
    final errors = run.stderr.toList();
    final code = await run.exitCode.timeout(_limit);
    return (code: code, output: await output, errors: await errors);
  }

  void expectStopped(PortableDartStopOutcome receipt) {
    expect(receipt.runtimeStopped, isTrue);
    expect(receipt.resourcesReleased, isTrue);
    for (final host in operations.hosts) {
      expect(host.activeWorkerCount, 0);
      expect(host.pendingSpawnCount, 0);
      expect(host.createdWorkerCount, host.exitedWorkerCount);
    }
    for (final scratch in operations.scratches) {
      expect(scratch.existsSync(), isFalse);
    }
    expect(project.existsSync(), isTrue, reason: 'projectRoot is borrowed');
  }

  test('synchronous handle stops before the setup continuation', () async {
    final handle = start('void main() { while (true) {} }');
    expect(operations.resolutions, 0);
    expect(operations.creations, 0);
    expect(operations.hosts, isEmpty);
    final first = handle.stopAndRelease(PortableDartStopReason.cancel);
    expect(
      handle.stopAndRelease(PortableDartStopReason.timeout),
      same(first),
    );
    expectStopped(await first.timeout(_limit));
    final outcome = await handle.completion.timeout(_limit);
    expect(outcome.exitCode, 130);
    expect(outcome.reason, PortableDartOutcomeReason.programExit);
    expect(await handle.run.exitCode, 130);
    expect(operations.resolutions, 0);
    expect(operations.creations, 0);
    expect(operations.stops, 0);
  });

  for (final reason in PortableDartStopReason.values) {
    test('early control $reason cannot manufacture success', () async {
      final handle = start('void main() {}');
      expectStopped(await handle.stopAndRelease(reason).timeout(_limit));
      final outcome = await handle.completion;
      final internal =
          reason == PortableDartStopReason.completed ||
          reason == PortableDartStopReason.receiverError;
      expect(outcome.exitCode, internal ? 127 : 130);
      expect(
        outcome.reason,
        internal
            ? PortableDartOutcomeReason.receiverError
            : PortableDartOutcomeReason.programExit,
      );
      expect(operations.resolutions, 0);
      expect(operations.creations, 0);
    });
  }

  test('path resolution quiesces before an early stop receipt', () async {
    final entered = Completer<void>();
    final release = Completer<void>();
    operations.resolve = (path) async {
      final root = await Directory(path).resolveSymbolicLinks();
      entered.complete();
      await release.future;
      return root;
    };
    final handle = start('void main() {}');
    await entered.future.timeout(_limit);
    final stopping = handle.stopAndRelease(PortableDartStopReason.cancel);
    var settled = false;
    unawaited(stopping.then((_) => settled = true));
    await Future<void>.delayed(Duration.zero);
    expect(settled, isFalse);
    expect(operations.creations, 0);
    release.complete();
    expectStopped(await stopping.timeout(_limit));
    expect(operations.creations, 0);
    expect(operations.hosts, isEmpty);
  });

  test('a rejected pending path does not deadlock cancellation', () async {
    final entered = Completer<void>();
    final release = Completer<void>();
    final failure = FileSystemException('controlled path failure', project.path);
    operations.resolve = (path) async {
      await Directory(path).resolveSymbolicLinks();
      entered.complete();
      await release.future;
      throw failure;
    };
    final handle = start('void main() {}');
    await entered.future.timeout(_limit);
    final stopping = handle.stopAndRelease(PortableDartStopReason.dispose);
    release.complete();
    expectStopped(await stopping.timeout(_limit));
    expect((await handle.completion).exitCode, 130);
    expect(operations.creations, 0);
    expect(operations.hosts, isEmpty);
  });

  test('late scratch ownership is recorded and deleted before receipt', () async {
    final entered = Completer<Directory>();
    final release = Completer<void>();
    operations.create = () async {
      final scratch = await Directory.systemTemp.createTemp('qfli_late_owner_');
      entered.complete(scratch);
      await release.future;
      return scratch;
    };
    final handle = start('void main() {}');
    final scratch = await entered.future.timeout(_limit);
    final stopping = handle.stopAndRelease(PortableDartStopReason.timeout);
    var settled = false;
    unawaited(stopping.then((_) => settled = true));
    await Future<void>.delayed(Duration.zero);
    expect(settled, isFalse);
    expect(scratch.existsSync(), isTrue);
    expect(operations.deletions, 0);
    release.complete();
    expectStopped(await stopping.timeout(_limit));
    expect(scratch.existsSync(), isFalse);
    expect(operations.deletions, 1);
    expect(operations.hosts, isEmpty);
  });

  test('scratch creation rejection settles both value promises', () async {
    final entered = Completer<void>();
    final release = Completer<void>();
    operations.create = () async {
      entered.complete();
      await release.future;
      throw FileSystemException('controlled create failure');
    };
    final handle = start('void main() {}');
    await entered.future.timeout(_limit);
    final stopping = handle.stopAndRelease(PortableDartStopReason.cancel);
    release.complete();
    expectStopped(await stopping.timeout(_limit));
    expect((await handle.completion).exitCode, 130);
    expect(operations.deletions, 0);
    expect(operations.hosts, isEmpty);
  });

  test('a stop during supervisor acquisition prevents root creation', () async {
    late PortableDartHandle handle;
    Future<PortableDartStopOutcome>? stopping;
    operations.supervisor = (output) {
      stopping = handle.stopAndRelease(PortableDartStopReason.cancel);
      return InterpretedIsolateSupervisorHost(
        orderedExitPort: output,
        unhandledErrorPort: output,
      );
    };
    handle = start('void main() { while (true) {} }');
    await handle.completion.timeout(_limit);
    expectStopped(await stopping!);
    expect(operations.hosts.single.createdWorkerCount, 0);
    expect(operations.stops, 1);
    expect(operations.deletions, 1);
  });

  test('stop owns an actually pending native root without startup noise', () async {
    late PortableDartHandle handle;
    Future<PortableDartStopOutcome>? stopping;
    final pending = Completer<void>();
    operations.supervisor = (output) {
      late InterpretedIsolateSupervisorHost host;
      host = InterpretedIsolateSupervisorHost(
        orderedExitPort: output,
        unhandledErrorPort: output,
        onSpawnRequested: () {
          expect(host.pendingSpawnCount, greaterThan(0));
          stopping = handle.stopAndRelease(PortableDartStopReason.cancel);
          pending.complete();
        },
      );
      return host;
    };
    handle = start('void main() { while (true) {} }');
    final errors = handle.run.stderr.toList();
    await pending.future.timeout(_limit);
    expectStopped(await stopping!.timeout(_limit));
    expect(operations.hosts.single.createdWorkerCount, 1);
    expect((await handle.completion).exitCode, 130);
    expect(await errors, isEmpty);
    expect(operations.stops, 1);
  });

  test('reentrant stop sees one published receipt and one cleanup', () async {
    late PortableDartHandle handle;
    Future<PortableDartStopOutcome>? reentrant;
    operations.stop = (host) {
      reentrant = handle.stopAndRelease(PortableDartStopReason.timeout);
      return host.stop();
    };
    handle = start('void main() {}');
    final outcome = await handle.completion.timeout(_limit);
    final stopping = handle.stopAndRelease(PortableDartStopReason.cancel);
    expect(reentrant, same(stopping));
    expectStopped(await stopping);
    expect(outcome.exitCode, 0);
    expect(outcome.reason, PortableDartOutcomeReason.completed);
    expect(operations.stops, 1);
    expect(operations.deletions, 1);
  });

  test('natural commitment survives cancellation during scratch cleanup', () async {
    final entered = Completer<void>();
    final release = Completer<void>();
    operations.remove = (scratch) async {
      entered.complete();
      await release.future;
      await scratch.delete(recursive: true);
    };
    final handle = start('void main() {}');
    await entered.future.timeout(_limit);
    final stopping = handle.stopAndRelease(PortableDartStopReason.cancel);
    release.complete();
    expectStopped(await stopping.timeout(_limit));
    final outcome = await handle.completion;
    expect(outcome.exitCode, 0);
    expect(outcome.reason, PortableDartOutcomeReason.completed);
    expect(operations.deletions, 1);
  });

  test('scratch failure is a cached false receipt with the legacy mapping', () async {
    operations.remove = (scratch) => Future<void>.error(
      FileSystemException('controlled delete denied', scratch.path),
    );
    final handle = start('void main() {}');
    final result = await collect(handle.run);
    final first = handle.stopAndRelease(PortableDartStopReason.completed);
    final receipt = await first.timeout(_limit);
    expect(receipt.runtimeStopped, isTrue);
    expect(receipt.resourcesReleased, isFalse);
    expect(
      handle.stopAndRelease(PortableDartStopReason.cancel),
      same(first),
    );
    expect(operations.deletions, 1);
    expect(operations.scratches.single.existsSync(), isTrue);
    expect(result.code, 127);
    expect(result.errors.join(), contains('controlled delete denied'));
    expect((await handle.completion).reason, PortableDartOutcomeReason.receiverError);
    await handle.run.cancel();
    expect(operations.deletions, 1);
  });

  test('scratch failure keeps an already committed program failure', () async {
    operations.remove = (scratch) => Future<void>.error(
      FileSystemException('controlled delete denied', scratch.path),
    );
    final handle = start(
      "void main() { throw StateError('controlled guest failure'); }",
    );
    final result = await collect(handle.run);
    final receipt = await handle.stopAndRelease(PortableDartStopReason.completed);
    expect(receipt.runtimeStopped, isTrue);
    expect(receipt.resourcesReleased, isFalse);
    expect(result.code, 1);
    expect((await handle.completion).reason, PortableDartOutcomeReason.programExit);
    expect(result.errors.join(), contains('controlled guest failure'));
    expect(result.errors.join(), contains('controlled delete denied'));
  });

  test('scratch failure keeps cancellation separate from release proof', () async {
    final acquired = Completer<void>();
    operations.supervisor = (output) {
      final host = InterpretedIsolateSupervisorHost(
        orderedExitPort: output,
        unhandledErrorPort: output,
        onSpawnRequested: () => acquired.complete(),
      );
      return host;
    };
    operations.remove = (scratch) => Future<void>.error(
      FileSystemException('controlled delete denied', scratch.path),
    );
    final handle = start('void main() { while (true) {} }');
    await acquired.future.timeout(_limit);
    final receipt = await handle
        .stopAndRelease(PortableDartStopReason.cancel)
        .timeout(_limit);
    expect(receipt.runtimeStopped, isTrue);
    expect(receipt.resourcesReleased, isFalse);
    expect((await handle.completion).exitCode, 130);
    expect((await handle.completion).reason, PortableDartOutcomeReason.programExit);
    await handle.run.cancel();
    expect(operations.deletions, 1);
  });

  test('an actual missing owned leaf is a successful release', () async {
    operations.remove = (scratch) async {
      await scratch.delete(recursive: true);
      // The second native deletion supplies the exact PathNotFoundException.
      await scratch.delete(recursive: true);
    };
    final handle = start('void main() {}');
    expect((await handle.completion.timeout(_limit)).exitCode, 0);
    expectStopped(await handle.stopAndRelease(PortableDartStopReason.completed));
    expect(operations.deletions, 1);
  });

  test('native stop failure retains owners and the original cancel error', () async {
    final failure = StateError('controlled native stop failure');
    operations.stop = (_) => Future<void>.error(failure);
    final handle = start('void main() {}');
    final errors = handle.run.stderr.toList();
    final outcome = await handle.completion.timeout(_limit);
    final first = handle.stopAndRelease(PortableDartStopReason.completed);
    final receipt = await first;
    expect(receipt.runtimeStopped, isFalse);
    expect(receipt.resourcesReleased, isFalse);
    expect(outcome.exitCode, 127);
    expect(outcome.reason, PortableDartOutcomeReason.receiverError);
    expect(operations.deletions, 0);
    expect(operations.scratches.single.existsSync(), isTrue);
    expect(operations.hosts.single.isStopped, isFalse);
    expect(handle.stopAndRelease(PortableDartStopReason.cancel), same(first));
    await expectLater(handle.run.cancel(), throwsA(same(failure)));
    expect((await errors).join(), contains('controlled native stop failure'));
    expect(operations.stops, 1);
  });

  test('legacy native spawn failure returns its failed run after cleanup', () async {
    final failure = IsolateSpawnException('controlled native spawn failure');
    operations.supervisor = (output) => _FailingSpawnHost(output, failure);
    final run = await legacy('void main() {}').timeout(_limit);
    final result = await collect(run);
    expect(result.code, 127);
    expect(result.errors.join(), contains('controlled native spawn failure'));
    expect(operations.deletions, 1);
    expect(operations.scratches.single.existsSync(), isFalse);
    expect(operations.hosts.single.isStopped, isTrue);
  });

  test('legacy pre-spawn errors preserve their original exception object', () async {
    final failure = FileSystemException('controlled path failure', project.path);
    operations.resolve = (_) => Future<String>.error(failure);
    await expectLater(legacy('void main() {}'), throwsA(same(failure)));
    expect(operations.creations, 0);
    expect(operations.hosts, isEmpty);
  });

  test('legacy scratch failure preserves its original exception object', () async {
    final failure = FileSystemException('controlled scratch failure');
    operations.create = () => Future<Directory>.error(failure);
    await expectLater(legacy('void main() {}'), throwsA(same(failure)));
    expect(operations.creations, 1);
    expect(operations.deletions, 0);
    expect(operations.hosts, isEmpty);
  });

  test('invalid controlled input is a value failure without an unused error future', () async {
    final handle = start('void main() {}', stdinBytes: [0xc0, 0xaf]);
    final outcome = await handle.completion.timeout(_limit);
    expect(outcome.exitCode, 127);
    expect(outcome.reason, PortableDartOutcomeReason.receiverError);
    expectStopped(await handle.stopAndRelease(PortableDartStopReason.completed));
    expect(operations.resolutions, 0);
    expect(operations.creations, 0);
  });

  test('controlled snapshots precede scheduled setup', () async {
    final arguments = ['before', ''];
    final bytes = utf8.encode('before\n');
    final packages = {
      'test': {
        'main.dart': '''
import 'dart:convert';
import 'dart:io';
void main(List<String> args) {
  args.add('private');
  print(jsonEncode(args));
  print(stdin.readLineSync(encoding: utf8));
}
''',
      },
    };
    final handle = runWithPortableDartRuntimeOperationsForTesting(
      operations,
      () => startPortableDartControlled(
        packages: packages,
        entryUri: 'package:test/main.dart',
        projectPath: project.path,
        argv: arguments,
        stdinBytes: bytes,
      ),
    );
    arguments[0] = 'after';
    bytes[0] = 120;
    packages['test']!['main.dart'] = "void main() { print('after'); }";
    final result = await collect(handle.run);
    expect(result.errors, isEmpty);
    expect(result.code, 0);
    expect(result.output, ['["before","","private"]', 'before']);
    expect(arguments, ['after', '']);
    expectStopped(await handle.stopAndRelease(PortableDartStopReason.completed));
  });

  test('actual Isolate.exit without mainDone settles as 127', () async {
    final handle = start('''
import 'dart:isolate';
void main() { Isolate.exit(); }
''');
    final result = await collect(handle.run);
    expect(result.code, 127);
    expect(result.errors, isEmpty);
    expect((await handle.completion).reason, PortableDartOutcomeReason.programExit);
    expectStopped(await handle.stopAndRelease(PortableDartStopReason.completed));
    expect(operations.hosts.single.createdWorkerCount, 1);
  });

  test('main return with a live timer remains cancellable', () async {
    final handle = start('''
import 'dart:async';
void main() {
  Timer.periodic(Duration(seconds: 1), (_) {});
  print('returned with timer');
}
''');
    final ready = Completer<void>();
    final output = handle.run.stdout.listen((line) {
      if (line == 'returned with timer') ready.complete();
    });
    var complete = false;
    unawaited(handle.completion.then((_) => complete = true));
    await ready.future.timeout(_limit);
    expect(complete, isFalse);
    final receipt = await handle
        .stopAndRelease(PortableDartStopReason.cancel)
        .timeout(_limit);
    expectStopped(receipt);
    expect((await handle.completion).exitCode, 130);
    await output.cancel();
  });

  for (final paused in [false, true]) {
    test('cleanup does not wait for line listeners (paused=$paused)', () async {
      final handle = start(
        "import 'dart:io'; void main() { stdout.write('a\\r\\nlast'); stderr.write('err'); }",
      );
      StreamSubscription<String>? subscription;
      if (paused) {
        subscription = handle.run.stdout.listen((_) {})..pause();
      }
      final outcome = await handle.completion.timeout(_limit);
      expect(outcome.exitCode, 0);
      expectStopped(
        await handle.stopAndRelease(PortableDartStopReason.completed).timeout(_limit),
      );
      subscription?.resume();
      await subscription?.cancel();
    });
  }

  test('legacy line streams preserve CRLF and final partial lines', () async {
    final run = await legacy('''
import 'dart:io';
void main() { stdout.write('a\\r\\nlast'); stderr.write('err'); }
''');
    final result = await collect(run);
    expect(result.code, 0);
    expect(result.output, ['a', 'last']);
    expect(result.errors, ['err']);
    await run.cancel();
    expect(operations.stops, 1);
    expect(operations.deletions, 1);
  });

  test('controlled receipt waits for a real nested heartbeat to stop', () async {
    final heartbeat = File(p.join(project.path, 'controlled-heartbeat.txt'));
    final handle = start('''
import 'dart:io';
import 'dart:isolate';
Future<void> main() async {
  await Isolate.run(() async {
    await Isolate.run(() {
      final file = File(${jsonEncode(heartbeat.path)});
      var count = 0;
      while (true) { file.writeAsStringSync('\${count++}'); }
    });
  });
}
''');
    final deadline = DateTime.now().add(_limit);
    while (!heartbeat.existsSync() && DateTime.now().isBefore(deadline)) {
      await Future<void>.delayed(const Duration(milliseconds: 10));
    }
    expect(heartbeat.existsSync(), isTrue, reason: 'actual nested worker started');
    final receipt = await handle
        .stopAndRelease(PortableDartStopReason.cancel)
        .timeout(_limit);
    expectStopped(receipt);
    expect(operations.hosts.single.createdWorkerCount, 3);
    final stopped = heartbeat.readAsStringSync();
    await Future<void>.delayed(const Duration(milliseconds: 100));
    expect(heartbeat.readAsStringSync(), stopped);
    expect((await handle.completion).exitCode, 130);
  });
}
