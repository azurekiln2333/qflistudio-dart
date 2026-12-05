import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:isolate';

import 'package:analyzer/dart/analysis/utilities.dart';
import 'package:analyzer/dart/ast/ast.dart';
import 'package:tom_d4rt/d4rt.dart';

/// Pure Dart execution shared by the product runner and the content verifier.
/// Output is split into lines, matching the shared editor runner contract.
class PortableDartRun {
  const PortableDartRun({
    required this.stdout,
    required this.stderr,
    required this.exitCode,
    required this.cancel,
  });

  final Stream<String> stdout;
  final Stream<String> stderr;
  final Future<int> exitCode;
  final Future<void> Function() cancel;
}

enum PortableDartStopReason {
  completed,
  cancel,
  timeout,
  dispose,
  receiverError,
  close,
}

enum PortableDartOutcomeReason { completed, programExit, receiverError }

class PortableDartOutcome {
  const PortableDartOutcome({required this.exitCode, required this.reason});

  final int exitCode;
  final PortableDartOutcomeReason reason;
}

class PortableDartStopOutcome {
  const PortableDartStopOutcome({
    required this.runtimeStopped,
    required this.resourcesReleased,
  });

  final bool runtimeStopped;
  final bool resourcesReleased;
}

/// A stop owner available before any asynchronous runtime acquisition begins.
/// Completion describes execution; only the stop receipt proves release.
class PortableDartHandle {
  const PortableDartHandle._({
    required this.run,
    required this.completion,
    required this.stopAndRelease,
  });

  final PortableDartRun run;
  final Future<PortableDartOutcome> completion;
  final Future<PortableDartStopOutcome> Function(PortableDartStopReason reason)
  stopAndRelease;
}

/// Runs preloaded sources with the existing asynchronous startup boundary.
/// Omitted stdin stays unavailable; an explicit empty input is finite EOF.
Future<PortableDartRun> startPortableDart({
  required Map<String, Map<String, String>> packages,
  required String entryUri,
  String? projectPath,
  List<String> argv = const [],
  List<int>? stdinBytes,
}) async {
  final controller = _PortableDartController(
    packages: packages,
    entryUri: entryUri,
    projectPath: projectPath,
    argv: argv,
    stdinBytes: stdinBytes,
  );
  final startup = await controller.startup;
  if (startup.waitForCleanup) await controller.cancelAfterStartup();
  final error = startup.error;
  if (error != null) Error.throwWithStackTrace(error, startup.stack!);
  return controller.handle.run;
}

/// Creates a single run controller synchronously and schedules its setup later.
/// This lifecycle handle does not provide bounded receiver output capture.
PortableDartHandle startPortableDartControlled({
  required Map<String, Map<String, String>> packages,
  required String entryUri,
  String? projectPath,
  List<String> argv = const [],
  List<int>? stdinBytes,
}) => _PortableDartController(
  packages: packages,
  entryUri: entryUri,
  projectPath: projectPath,
  argv: argv,
  stdinBytes: stdinBytes,
).handle;

final _portableOperationsKey = Object();

/// Test seams around real acquisitions; production uses these native defaults.
/// Override individual operations, never the run controller or worker registry.
class PortableDartRuntimeTestOperations {
  const PortableDartRuntimeTestOperations();

  Future<String> resolveProjectPath(String path) =>
      Directory(path).resolveSymbolicLinks();

  Future<Directory> createScratch() =>
      Directory.systemTemp.createTemp('qfli_dart_run_');

  Future<void> deleteScratch(Directory scratch) async {
    await scratch.delete(recursive: true);
  }

  ReceivePort createMessagePort() => ReceivePort();

  InterpretedIsolateSupervisorHost createSupervisor(SendPort output) =>
      InterpretedIsolateSupervisorHost(
        orderedExitPort: output,
        unhandledErrorPort: output,
      );

  Future<void> stopSupervisor(InterpretedIsolateSupervisorHost host) => host.stop();
}

/// Scopes deterministic acquisition gates/failures without changing either API.
T runWithPortableDartRuntimeOperationsForTesting<T>(
  PortableDartRuntimeTestOperations operations,
  T Function() body,
) => runZoned(body, zoneValues: {_portableOperationsKey: operations});

class _StartupOutcome {
  const _StartupOutcome({this.error, this.stack, this.waitForCleanup = false});

  final Object? error;
  final StackTrace? stack;
  final bool waitForCleanup;
}

class _NativeStopOutcome {
  const _NativeStopOutcome(this.stopped, [this.error, this.stack]);

  final bool stopped;
  final Object? error;
  final StackTrace? stack;
}

class _PortableDartController {
  _PortableDartController({
    required Map<String, Map<String, String>> packages,
    required this.entryUri,
    required this.projectPath,
    required List<String> argv,
    required List<int>? stdinBytes,
  }) : _operations =
           Zone.current[_portableOperationsKey]
                   as PortableDartRuntimeTestOperations? ??
           const PortableDartRuntimeTestOperations() {
    handle = PortableDartHandle._(
      run: PortableDartRun(
        stdout: _output.stream,
        stderr: _errors.stream,
        exitCode: _exitCode.future,
        cancel: cancelAfterStartup,
      ),
      completion: _completion.future,
      stopAndRelease: stopAndRelease,
    );
    try {
      final snapshot = _snapshotInputs(packages, entryUri, argv, stdinBytes);
      _sources = snapshot.sources;
      _arguments = snapshot.arguments;
      _input = snapshot.input;
    } catch (error, stack) {
      _validationError = error;
      _validationStack = stack;
    }
    scheduleMicrotask(_setup);
  }

  final String entryUri;
  final String? projectPath;
  final PortableDartRuntimeTestOperations _operations;
  final _output = _OutputLines();
  final _errors = _OutputLines();
  final _exitCode = Completer<int>();
  final _completion = Completer<PortableDartOutcome>();
  final _startup = Completer<_StartupOutcome>();
  final _setupQuiesced = Completer<void>();
  late final PortableDartHandle handle;
  Map<String, String> _sources = const {};
  List<String> _arguments = const [];
  List<int>? _input;
  Object? _validationError;
  StackTrace? _validationStack;
  Directory? _scratch;
  ReceivePort? _messages;
  StreamSubscription<dynamic>? _subscription;
  InterpretedIsolateSupervisorHost? _host;
  Completer<void>? _outputDrained;
  Future<_NativeStopOutcome>? _nativeStop;
  _NativeStopOutcome? _nativeOutcome;
  Completer<PortableDartStopOutcome>? _cleanup;
  Future<void>? _legacyCancel;
  int _terminalCode = 127;
  PortableDartOutcomeReason _terminalReason =
      PortableDartOutcomeReason.receiverError;
  int _exitedWorkers = 0;
  bool _mainCompleted = false;

  Future<_StartupOutcome> get startup => _startup.future;
  bool get _finishing => _cleanup != null;

  Future<void> _setup() async {
    var spawning = false;
    try {
      final validation = _validationError;
      if (validation != null) {
        _startup.complete(
          _StartupOutcome(error: validation, stack: _validationStack),
        );
        _finish(127, PortableDartOutcomeReason.receiverError);
        return;
      }
      if (_finishing) return;
      final path = projectPath;
      final root = path == null
          ? null
          : await _operations.resolveProjectPath(path);
      if (_finishing) return;
      _scratch = await _operations.createScratch();
      if (_finishing) return;
      final scratch = _scratch!;
      final messages = _operations.createMessagePort();
      _messages = messages;
      if (_finishing) return;
      _subscription = messages.listen(_onMessage);
      final host = _operations.createSupervisor(messages.sendPort);
      _host = host;
      if (_finishing) {
        _stopNative(host);
        return;
      }
      spawning = true;
      await host.spawn(
        _execute,
        (
          output: messages.sendPort,
          broker: host.sendPort,
          sources: _sources,
          entryUri: entryUri,
          projectPath: root ?? scratch.path,
          scratchPath: scratch.path,
          argv: _arguments,
          stdinBytes: _input,
        ),
        onError: messages.sendPort,
        debugName: 'qfli-dart-portable',
      );
      _startup.complete(const _StartupOutcome());
      if (!_finishing) unawaited(_observeIdle(host));
    } catch (error, stack) {
      if (spawning) {
        if (!_finishing) {
          _errors.add('无法启动 Dart 便携运行时：$error\n');
        }
        _startup.complete(const _StartupOutcome(waitForCleanup: true));
      } else {
        _startup.complete(_StartupOutcome(error: error, stack: stack));
      }
      _finish(127, PortableDartOutcomeReason.receiverError);
    } finally {
      if (!_startup.isCompleted) _startup.complete(const _StartupOutcome());
      _setupQuiesced.complete();
    }
  }

  void _onMessage(dynamic message) {
    if (_finishing) return;
    if (message is Map) {
      switch (message['type']) {
        case 'stdout':
          _output.add(message['data'] as String);
        case 'stderr':
          _errors.add(message['data'] as String);
        case 'mainDone':
          _mainCompleted = true;
        case 'workerExited':
          _exitedWorkers++;
          if (_exitedWorkers == _host!.createdWorkerCount) _releaseOutputWait();
        case 'failed':
          _finish(message['code'] as int, PortableDartOutcomeReason.programExit);
      }
    } else if (message is List && message.isNotEmpty) {
      _errors.add('${message.first}\n');
      _finish(1, PortableDartOutcomeReason.programExit);
    }
  }

  Future<void> _observeIdle(InterpretedIsolateSupervisorHost host) async {
    try {
      await host.waitForIdle();
      if (_finishing) return;
      if (_exitedWorkers < host.createdWorkerCount) {
        _outputDrained ??= Completer<void>();
        await _outputDrained!.future;
      }
      if (_finishing) return;
      _finish(
        _mainCompleted ? 0 : 127,
        _mainCompleted
            ? PortableDartOutcomeReason.completed
            : PortableDartOutcomeReason.programExit,
      );
    } catch (error) {
      if (_finishing) return;
      _errors.add('无法停止 Dart 便携运行时：$error\n');
      _finish(127, PortableDartOutcomeReason.receiverError);
    }
  }

  Future<PortableDartStopOutcome> stopAndRelease(PortableDartStopReason reason) {
    final existing = _cleanup;
    if (existing != null) return existing.future;
    final internal =
        reason == PortableDartStopReason.receiverError ||
        reason == PortableDartStopReason.completed;
    return _finish(
      internal ? 127 : 130,
      internal
          ? PortableDartOutcomeReason.receiverError
          : PortableDartOutcomeReason.programExit,
    );
  }

  Future<void> cancelAfterStartup() => _legacyCancel ??=
      stopAndRelease(PortableDartStopReason.cancel).then((_) {
        final result = _nativeOutcome;
        final error = result?.error;
        if (error != null) Error.throwWithStackTrace(error, result!.stack!);
      });

  Future<PortableDartStopOutcome> _finish(
    int code,
    PortableDartOutcomeReason reason,
  ) {
    final existing = _cleanup;
    if (existing != null) return existing.future;
    _terminalCode = code;
    _terminalReason = reason;
    final cleanup = Completer<PortableDartStopOutcome>();
    _cleanup = cleanup;
    final host = _host;
    if (host != null) _stopNative(host);
    unawaited(_release());
    return cleanup.future;
  }

  Future<_NativeStopOutcome> _stopNative(InterpretedIsolateSupervisorHost host) {
    final existing = _nativeStop;
    if (existing != null) return existing;
    final stopped = Completer<_NativeStopOutcome>();
    _nativeStop = stopped.future;
    unawaited(() async {
      _NativeStopOutcome result;
      try {
        await _operations.stopSupervisor(host);
        if (!host.isStopped ||
            host.activeWorkerCount != 0 ||
            host.pendingSpawnCount != 0 ||
            host.createdWorkerCount != host.exitedWorkerCount) {
          throw StateError('Portable worker exit ownership is unconfirmed.');
        }
        result = const _NativeStopOutcome(true);
      } catch (error, stack) {
        result = _NativeStopOutcome(false, error, stack);
      }
      _nativeOutcome = result;
      stopped.complete(result);
    }());
    return stopped.future;
  }

  void _releaseOutputWait() {
    _outputDrained?.complete();
    _outputDrained = null;
  }

  Future<void> _release() async {
    await _setupQuiesced.future;
    final host = _host;
    final native = host == null
        ? const _NativeStopOutcome(true)
        : await _stopNative(host);
    var released = native.stopped;
    var code = _terminalCode;
    var reason = _terminalReason;
    if (!native.stopped) {
      _errors.add('无法停止 Dart 便携运行时：${native.error}\n');
      code = 127;
      reason = PortableDartOutcomeReason.receiverError;
    } else {
      _releaseOutputWait();
      try {
        await _subscription?.cancel();
        _messages?.close();
        _subscription = null;
        _messages = null;
      } catch (error) {
        released = false;
        _errors.add('无法释放 Dart 运行消息：$error\n');
        if (code == 0) {
          code = 127;
          reason = PortableDartOutcomeReason.receiverError;
        }
      }
      final scratch = _scratch;
      if (scratch != null) {
        try {
          await _operations.deleteScratch(scratch);
          _scratch = null;
        } catch (error) {
          if (error is PathNotFoundException && error.path == scratch.path) {
            _scratch = null;
          } else {
            released = false;
            final message = error is FileSystemException ? error.message : error;
            _errors.add('无法清理 Dart 临时目录：$message\n');
            if (code == 0) {
              code = 127;
              reason = PortableDartOutcomeReason.receiverError;
            }
          }
        }
      }
    }
    _output.close();
    _errors.close();
    _exitCode.complete(code);
    _completion.complete(PortableDartOutcome(exitCode: code, reason: reason));
    _cleanup!.complete(
      PortableDartStopOutcome(
        runtimeStopped: native.stopped,
        resourcesReleased: released,
      ),
    );
    if (released) {
      _host = null;
      _sources = const {};
      _arguments = const [];
      _input = null;
    }
  }
}

({Map<String, String> sources, List<String> arguments, List<int>? input})
_snapshotInputs(
  Map<String, Map<String, String>> packages,
  String entryUri,
  List<String> argv,
  List<int>? stdinBytes,
) {
  if (argv.length > 64) {
    throw ArgumentError.value(argv, 'argv', '最多支持 64 个参数');
  }
  final arguments = List<String>.unmodifiable(argv);
  var argumentBytes = 0;
  for (final argument in arguments) {
    if (argument.length > 4096 || argument.contains('\u0000')) {
      throw ArgumentError.value(argv, 'argv', '参数不得含 NUL 或超过 4096 字节');
    }
    final bytes = utf8.encode(argument);
    if (bytes.length > 4096) {
      throw ArgumentError.value(argv, 'argv', '参数不得含 NUL 或超过 4096 字节');
    }
    argumentBytes += bytes.length;
  }
  if (argumentBytes > 16384) {
    throw ArgumentError.value(argv, 'argv', '参数总长不得超过 16384 字节');
  }
  if (stdinBytes != null && stdinBytes.length > 4096) {
    throw ArgumentError.value(stdinBytes, 'stdinBytes', '输入不得超过 4096 字节');
  }
  final input = stdinBytes == null ? null : List<int>.unmodifiable(stdinBytes);
  if (input != null) {
    if (input.any((byte) => byte <= 0 || byte > 255)) {
      throw ArgumentError.value(
        stdinBytes,
        'stdinBytes',
        '输入不得含 NUL、无效字节或超过 4096 字节',
      );
    }
    utf8.decode(input);
  }
  final sources = <String, String>{
    for (final package in packages.entries)
      for (final file in package.value.entries)
        'package:${package.key}/${file.key}': file.value,
  };
  if (!sources.containsKey(entryUri)) {
    throw ArgumentError.value(entryUri, 'entryUri', '找不到预加载的入口源码');
  }
  return (sources: sources, arguments: arguments, input: input);
}

typedef _ExecutionRequest = ({
  SendPort output,
  SendPort broker,
  Map<String, String> sources,
  String entryUri,
  String projectPath,
  String scratchPath,
  List<String> argv,
  List<int>? stdinBytes,
});

Future<void> _execute(_ExecutionRequest request) async {
  InterpretedIsolateSupervisor.spawnBrokerPort = request.broker;
  void failed(Object error) {
    request.output.send({'type': 'stderr', 'data': '$error\n'});
    request.output.send({
      'type': 'failed',
      'code': error is SourceCodeD4rtException ? 127 : 1,
    });
  }

  await runZonedGuarded(
    () async {
      try {
        final runtime =
            D4rt(
                hostPolicy: OfflineHostPolicy(
                  projectPath: request.projectPath,
                  scratchPath: request.scratchPath,
                  output: request.output,
                  stdinBytes: request.stdinBytes,
                ),
              )
              ..grant(FilesystemPermission.readPath(request.projectPath))
              ..grant(FilesystemPermission.writePath(request.projectPath))
              ..grant(FilesystemPermission.readPath(request.scratchPath))
              ..grant(FilesystemPermission.writePath(request.scratchPath))
              ..grant(IsolatePermission.any);
        final source = request.sources[request.entryUri]!;
        await Future<Object?>.value(
          runtime.execute(
            source: source,
            sourceUri: request.entryUri,
            sources: request.sources,
            positionalArgs: _mainAcceptsArguments(source)
                ? [List<String>.of(request.argv)]
                : const [],
          ),
        );
        request.output.send({'type': 'mainDone'});
      } on Object catch (error) {
        failed(error);
      }
    },
    (error, stack) => failed(error),
    zoneSpecification: ZoneSpecification(
      print: (self, parent, zone, line) {
        request.output.send({'type': 'stdout', 'data': '$line\n'});
      },
    ),
  );
}

bool _mainAcceptsArguments(String source) {
  final unit = parseString(content: source, throwIfDiagnostics: false).unit;
  return unit.declarations.whereType<FunctionDeclaration>().any(
    (declaration) =>
        declaration.name.lexeme == 'main' &&
        (declaration.functionExpression.parameters?.parameters.isNotEmpty ??
            false),
  );
}

class _OutputLines {
  final _controller = StreamController<String>();
  String _pending = '';

  Stream<String> get stream => _controller.stream;

  void add(String chunk) {
    _pending += chunk;
    var newline = _pending.indexOf('\n');
    while (newline >= 0) {
      final line = _pending.substring(0, newline);
      _controller.add(
        line.endsWith('\r') ? line.substring(0, line.length - 1) : line,
      );
      _pending = _pending.substring(newline + 1);
      newline = _pending.indexOf('\n');
    }
  }

  void close() {
    if (_pending.isNotEmpty) _controller.add(_pending);
    _pending = '';
    unawaited(_controller.close());
  }
}
