import AVFoundation
import Foundation
import Speech
import UIKit

protocol SpeechCapturing: Sendable {
    var startsMediaSession: Bool { get }
    func start() async throws -> AsyncThrowingStream<SpeechCaptureEvent, any Error>
    func finish() async throws
    func cancel() async
}

extension SpeechCapturing {
    var startsMediaSession: Bool { false }
}

enum SpeechCaptureEvent {
    case preparing
    case recording(localeIdentifier: String)
    case transcript(String)
}

enum SpeechCaptureError: Error {
    case unavailable
    case unsupportedLocale
    case permissionDenied
    case microphoneUnavailable
    case failed
}

/// Prevent the system dimming announcement from reaching the open microphone.
/// Multiple windows can share the application idle timer.
@MainActor
final class DictationIdleTimer {
    static let shared = DictationIdleTimer()
    private var sessions: Set<UUID> = []
    private var previous = false

    func begin(_ id: UUID, on application: any DictationIdleTiming = UIApplication.shared) {
        if sessions.isEmpty {
            previous = application.isIdleTimerDisabled
            application.isIdleTimerDisabled = true
        }
        sessions.insert(id)
    }

    func end(_ id: UUID, on application: any DictationIdleTiming = UIApplication.shared) {
        guard sessions.remove(id) != nil, sessions.isEmpty else { return }
        application.isIdleTimerDisabled = previous
    }
}

@MainActor
protocol DictationIdleTiming: AnyObject {
    var isIdleTimerDisabled: Bool { get set }
}

extension UIApplication: DictationIdleTiming {}

/// Engine startup alone does not mean the analyzer is receiving audio.
struct DictationAudioReady: Sendable {
    private let signal = AsyncStream<Void>.makeStream(bufferingPolicy: .bufferingOldest(1))

    func receivedSample() {
        signal.continuation.yield(())
        signal.continuation.finish()
    }

    func wait(timeout: Duration = .seconds(4)) async throws {
        let deadline = Task {
            try await Task.sleep(for: timeout)
            signal.continuation.finish()
        }
        defer { deadline.cancel() }
        var iterator = signal.stream.makeAsyncIterator()
        let received: Void? = await iterator.next()
        try Task.checkCancellation()
        guard received != nil else { throw SpeechCaptureError.failed }
    }
}

private enum CaptureTranscriber {
    case speech(SpeechTranscriber)
    case dictation(DictationTranscriber)

    var module: any SpeechModule {
        switch self {
        case .speech(let transcriber): transcriber
        case .dictation(let transcriber): transcriber
        }
    }
}

/// Match only isolated announcements near their corresponding events. A sentence
/// containing a possible echo is kept intact, including names and quantities.
struct DictationAnnouncementWindow {
    let started: TimeInterval
    private var screenshots: [TimeInterval] = []

    mutating func screenshot(at time: TimeInterval) {
        screenshots.append(time - started)
        if screenshots.count > 8 { screenshots.removeFirst() }
    }

    func isAnnouncement(_ text: String, from start: TimeInterval, to end: TimeInterval) -> Bool {
        guard start.isFinite, end.isFinite, start >= 0, end >= start else { return false }
        let phrase = text.lowercased().split(whereSeparator: { !$0.isLetter && !$0.isNumber }).joined(separator: " ")
        switch phrase {
        case "captura", "capturas", "captura de pantalla", "screenshot", "screenshots":
            return screenshots.contains { start >= $0 - 0.4 && end <= $0 + 2.5 }
        default:
            return false
        }
    }
}

/// A provisional result replaces the current segment. Only final results extend the prefix.
struct DictationTranscript {
    private var confirmed = ""
    private var displayed = ""

    mutating func update(_ segment: String, isFinal: Bool, from start: TimeInterval, to end: TimeInterval,
                         announcements: DictationAnnouncementWindow?) -> String? {
        let echo = announcements?.isAnnouncement(segment, from: start, to: end) == true
        let content = segment.lazy.filter { $0.isLetter || $0.isNumber }.prefix(4)
        // Keep punctuation attached to established speech, never as the first result.
        let isolated = confirmed.isEmpty && content.isEmpty
        let tentative = announcements != nil && !isFinal && content.count < 4
        let next = echo || isolated || tentative ? confirmed : confirmed + segment
        if isFinal { confirmed = next }
        guard next != displayed else { return nil }
        displayed = next
        return next
    }
}

enum DictationEchoMode {
    case speaker, voice

    static func candidates(verifySpeakerEcho: Bool) -> [Self] {
        verifySpeakerEcho ? [.speaker, .voice] : [.voice]
    }

    func isActive(speaker: Bool, voice: Bool) -> Bool {
        self == .speaker ? speaker : voice
    }
}

actor SpeechCaptureService: SpeechCapturing {
    private let localeIdentifier: String
    nonisolated let startsMediaSession: Bool
    private var announcements: DictationAnnouncementWindow?
    private var captureID: UUID?
    private var stopProcessedInput: (() -> Void)?
    private var provider: CaptureInputSequenceProvider?
    private var analyzer: SpeechAnalyzer?
    private var captureTask: Task<Void, Never>?
    private var interruptionTasks: [Task<Void, Never>] = []
    private var continuation: AsyncThrowingStream<SpeechCaptureEvent, any Error>.Continuation?
    private var isRecording = false
    private var isFinishing = false
    private var isStopping = false
    private var restoreAudioSettings: (() -> Void)?

    init(localeIdentifier: String, startsMediaSession: Bool = false) {
        self.localeIdentifier = localeIdentifier
        self.startsMediaSession = startsMediaSession
    }

    func start() async throws -> AsyncThrowingStream<SpeechCaptureEvent, any Error> {
        try Task.checkCancellation()
        guard captureID == nil, !isStopping else { throw SpeechCaptureError.failed }

        let id = UUID()
        let stream = AsyncThrowingStream<SpeechCaptureEvent, any Error>.makeStream(
            bufferingPolicy: .bufferingNewest(16)
        )
        captureID = id
        isFinishing = false
        continuation = stream.continuation
        stream.continuation.onTermination = { [weak self] termination in
            if case .cancelled = termination {
                Task {
                    await self?.cancel(captureID: id)
                }
            }
        }
        stream.continuation.yield(.preparing)
        captureTask = Task {
            await runCapture(id: id)
        }
        return stream.stream
    }

    func finish() async throws {
        guard let id = captureID else { return }
        guard !isFinishing else { return }
        guard isRecording, let analyzer, let captureTask else {
            await cancel()
            return
        }

        isFinishing = true
        stopCaptureInput()
        await DictationIdleTimer.shared.end(id)
        do {
            try await analyzer.finalizeAndFinishThroughEndOfInput()
            await captureTask.value
        } catch {
            await cancel(captureID: id)
            if error is CancellationError {
                throw CancellationError()
            }
            throw SpeechCaptureError.failed
        }
    }

    func cancel() async {
        guard let id = captureID else { return }
        isStopping = true
        captureID = nil
        let task = captureTask
        let currentAnalyzer = analyzer
        captureTask = nil
        analyzer = nil
        task?.cancel()
        stopCaptureInput()
        continuation?.finish()
        continuation = nil
        await currentAnalyzer?.cancelAndFinishNow()
        await task?.value
        deactivateAudioSession()
        await DictationIdleTimer.shared.end(id)
        isFinishing = false
        isStopping = false
    }

    private func runCapture(id: UUID) async {
        do {
            let transcriber = try await prepareCapture(id: id)
            switch transcriber {
            case .speech(let module):
                try await consumeResults(module, id: id) { String($0.text.characters) }
            case .dictation(let module):
                try await consumeResults(module, id: id) { String($0.text.characters) }
            }
            try checkCapture(id)
            guard isFinishing else { throw SpeechCaptureError.failed }
            await completeCapture(id: id, error: nil)
        } catch is CancellationError {
            await completeCapture(id: id, error: nil)
        } catch {
            await completeCapture(id: id, error: error as? SpeechCaptureError ?? .failed)
        }
    }

    private func consumeResults<Module: SpeechModule>(
        _ module: Module,
        id: UUID,
        text: @Sendable (Module.Result) -> String
    ) async throws {
        var transcript = DictationTranscript()
        for try await result in module.results {
            try checkCapture(id)
            if let value = transcript.update(text(result), isFinal: result.isFinal,
                                             from: result.range.start.seconds, to: result.range.end.seconds,
                                             announcements: announcements) {
                continuation?.yield(.transcript(value))
            }
        }
    }

    private func selectTranscriber(id: UUID) async throws -> (CaptureTranscriber, Locale) {
        try checkCapture(id)
        let requestedLocale = Locale(identifier: localeIdentifier)
        if SpeechTranscriber.isAvailable,
           let locale = await SpeechTranscriber.supportedLocale(equivalentTo: requestedLocale) {
            try checkCapture(id)
            return (.speech(SpeechTranscriber(locale: locale, preset: .progressiveTranscription)), locale)
        }
        try checkCapture(id)
        // The dictation module keeps recognition on-device on hardware or locales without SpeechTranscriber.
        guard let locale = await DictationTranscriber.supportedLocale(equivalentTo: requestedLocale) else {
            throw SpeechCaptureError.unsupportedLocale
        }
        try checkCapture(id)
        return (.dictation(DictationTranscriber(locale: locale, preset: .progressiveLongDictation)), locale)
    }

    private func prepareCapture(id: UUID) async throws -> CaptureTranscriber {
        let (transcriber, locale) = try await selectTranscriber(id: id)
        let module = transcriber.module
        guard await AVCaptureDevice.requestAccess(for: .audio) else { throw SpeechCaptureError.permissionDenied }
        try checkCapture(id)

        if let request = try await AssetInventory.assetInstallationRequest(supporting: [module]) {
            try checkCapture(id)
            try await request.downloadAndInstall()
        }
        try checkCapture(id)
        let voiceOver = await UIAccessibility.isVoiceOverRunning
        try checkCapture(id)
        if voiceOver && startsMediaSession {
            await DictationIdleTimer.shared.begin(id)
            try checkCapture(id)
            guard await UIApplication.shared.applicationState == .active else { throw CancellationError() }
            try checkCapture(id)
        }
        let speechAnalyzer = SpeechAnalyzer(modules: [module])
        analyzer = speechAnalyzer
        let ready = voiceOver && startsMediaSession ? DictationAudioReady() : nil
        let started: TimeInterval
        if voiceOver, !ProcessInfo.processInfo.isiOSAppOnMac,
           let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [module]),
           let samples = try processedInput(id: id, format: format) {
            started = ProcessInfo.processInfo.systemUptime
            if let ready {
                try await speechAnalyzer.start(inputSequence: samples.map { sample in
                    ready.receivedSample()
                    return sample
                })
            } else {
                try await speechAnalyzer.start(inputSequence: samples)
            }
        } else {
            try checkCapture(id)
            let captureProvider = try await makeCaptureProvider(transcriber: module)
            try checkCapture(id)
            provider = captureProvider
            if let ready {
                try await speechAnalyzer.start(inputSequence: captureProvider.analyzerInputs.map { sample in
                    ready.receivedSample()
                    return sample
                })
            } else {
                try await speechAnalyzer.start(inputSequence: captureProvider.analyzerInputs)
            }
            try checkCapture(id)
            observeInterruptions(id: id, session: captureProvider.captureSession)
            configureAudio(for: captureProvider.captureSession, voiceOver: voiceOver)
            started = ProcessInfo.processInfo.systemUptime
            captureProvider.captureSession.startRunning()
            guard captureProvider.captureSession.isRunning else { throw SpeechCaptureError.failed }
        }
        try checkCapture(id)
        if voiceOver && startsMediaSession {
            announcements = DictationAnnouncementWindow(started: started)
            let screenshots = NotificationCenter.default.notifications(named: UIApplication.userDidTakeScreenshotNotification)
                .map { _ in ProcessInfo.processInfo.systemUptime }
            interruptionTasks.append(Task {
                for await time in screenshots {
                    guard !Task.isCancelled, captureID == id else { return }
                    announcements?.screenshot(at: time)
                }
            })
        }
        try await ready?.wait()
        try checkCapture(id)
        isRecording = true
        continuation?.yield(.recording(localeIdentifier: locale.identifier))
        return transcriber
    }

    private func makeCaptureProvider(transcriber: any SpeechModule) async throws -> CaptureInputSequenceProvider {
        guard let microphone = AVCaptureDevice.default(for: .audio) else {
            throw SpeechCaptureError.microphoneUnavailable
        }
        guard ProcessInfo.processInfo.isiOSAppOnMac else {
            return try await CaptureInputSequenceProvider.providerWithSession(
                from: microphone,
                compatibleWith: [transcriber]
            )
        }

        // On macOS 27.2 beta, the convenience factory calls setAudioSettings:, unavailable to iOS apps on Mac.
        // The explicit initializer converts native capture samples to the analyzer's supported format.
        guard let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [transcriber]) else {
            throw SpeechCaptureError.unavailable
        }
        try Task.checkCancellation()
        let session = AVCaptureSession()
        let input = try AVCaptureDeviceInput(device: microphone)
        let captureProvider = try CaptureInputSequenceProvider(session: session, analyzerFormat: format, priority: nil)
        session.beginConfiguration()
        defer { session.commitConfiguration() }
        guard session.canAddInput(input) else { throw SpeechCaptureError.microphoneUnavailable }
        session.addInput(input)
        let output = captureProvider.captureAudioDataOutput
        guard session.canAddOutput(output) else { throw SpeechCaptureError.failed }
        session.addOutput(output)
        return captureProvider
    }

    private func checkCapture(_ id: UUID) throws {
        try Task.checkCancellation()
        guard captureID == id, !isStopping else { throw CancellationError() }
    }

    private func cancel(captureID id: UUID) async {
        guard captureID == id else { return }
        await cancel()
    }

    private func completeCapture(id: UUID, error: SpeechCaptureError?) async {
        guard captureID == id else { return }
        isStopping = true
        captureID = nil
        let currentAnalyzer = analyzer
        let currentTask = captureTask
        analyzer = nil
        captureTask = nil
        stopCaptureInput()
        if let error {
            currentTask?.cancel()
            continuation?.finish(throwing: error)
            await currentAnalyzer?.cancelAndFinishNow()
        } else {
            continuation?.finish()
        }
        continuation = nil
        deactivateAudioSession()
        await DictationIdleTimer.shared.end(id)
        isFinishing = false
        isStopping = false
    }

    private func stopCaptureInput() {
        interruptionTasks.forEach {
            $0.cancel()
        }
        interruptionTasks.removeAll()
        stopProcessedInput?()
        stopProcessedInput = nil
        provider?.captureSession.stopRunning()
        // Stopping alone does not terminate analyzerInputs. Releasing the provider also releases its audio output.
        provider = nil
        isRecording = false
    }

    private func observeInterruptions(id: UUID, session: AVCaptureSession) {
        let sessionID = ObjectIdentifier(session)
        let names = [
            AVCaptureSession.wasInterruptedNotification,
            AVCaptureSession.runtimeErrorNotification,
            AVCaptureSession.didStopRunningNotification
        ]
        interruptionTasks = names.map { name in
            // Map notifications to a Sendable identity before they cross an isolation boundary.
            let events = NotificationCenter.default.notifications(named: name).compactMap { notification in
                notification.object.map { ObjectIdentifier($0 as AnyObject) }
            }
            return Task {
                for await sourceID in events {
                    guard !Task.isCancelled, captureID == id else { return }
                    if sourceID == sessionID, !isFinishing {
                        await completeCapture(id: id, error: .failed)
                        return
                    }
                }
            }
        }
    }

    // VoiceOver can be picked up by the built-in microphone. Process the signal before
    // transcription, keeping the native capture path for headphones and unsupported routes.
    private func processedInput(id: UUID, format: AVAudioFormat) throws
        -> AsyncThrowingStream<AnalyzerInput, any Error>? {
        try checkCapture(id)
        let audio = AVAudioSession.sharedInstance()
        // An inactive session may not yet have an output. Never reroute connected headphones.
        guard audio.currentRoute.outputs.allSatisfy({
            $0.portType == .builtInSpeaker || $0.portType == .builtInReceiver
        }) else { return nil }

        // Try the speaker-reference path first. A requested preference is
        // insufficient: verify the actual input after session activation.
        for mode in DictationEchoMode.candidates(verifySpeakerEcho: startsMediaSession) {
            try checkCapture(id)
            if let input = engineInput(id: id, format: format, echoMode: mode) { return input }
        }
        return nil
    }

    private func engineInput(id: UUID, format: AVAudioFormat, echoMode: DictationEchoMode)
        -> AsyncThrowingStream<AnalyzerInput, any Error>? {
        let audio = AVAudioSession.sharedInstance()
        let previousEcho = audio.prefersEchoCancelledInput
        let category = audio.category
        let mode = audio.mode
        let options = audio.categoryOptions
        let haptics = audio.allowHapticsAndSystemSoundsDuringRecording
        restoreAudioSettings = {
            if echoMode == .speaker {
                try? audio.setPrefersEchoCancelledInput(previousEcho)
            }
            try? audio.setCategory(category, mode: mode, options: options)
            try? audio.setAllowHapticsAndSystemSoundsDuringRecording(haptics)
        }
        let engine = AVAudioEngine()
        do {
            try audio.setCategory(.playAndRecord, mode: echoMode == .speaker ? .default : .voiceChat,
                                  options: [.defaultToSpeaker, .allowBluetoothHFP])
            if echoMode == .speaker {
                guard audio.isEchoCancelledInputAvailable else { throw SpeechCaptureError.unavailable }
                try audio.setPrefersEchoCancelledInput(true)
            }
            try audio.setActive(true)
            guard audio.currentRoute.outputs.contains(where: { $0.portType == .builtInSpeaker }) else {
                throw SpeechCaptureError.unavailable
            }
            let node = engine.inputNode
            if echoMode == .voice {
                try node.setVoiceProcessingEnabled(true)
                node.isVoiceProcessingAGCEnabled = false
            }
            guard echoMode.isActive(speaker: audio.isEchoCancelledInputEnabled,
                                    voice: node.isVoiceProcessingEnabled) else {
                throw SpeechCaptureError.unavailable
            }
            try? audio.setAllowHapticsAndSystemSoundsDuringRecording(true)
            let source = node.outputFormat(forBus: 0)
            guard source.sampleRate > 0, source.channelCount > 0,
                  let converter = AVAudioConverter(from: source, to: format) else {
                throw SpeechCaptureError.unavailable
            }
            let buffers = AsyncStream<AVReadOnlyAudioPCMBuffer>.makeStream(bufferingPolicy: .bufferingOldest(32))
            let inputs = AsyncThrowingStream<AnalyzerInput, any Error>.makeStream(bufferingPolicy: .bufferingOldest(32))
            try node.installAudioTap(onBus: 0, bufferSize: 2048, format: nil) { buffer, _ in
                if case .dropped = buffers.continuation.yield(buffer) {
                    inputs.continuation.finish(throwing: SpeechCaptureError.failed)
                    buffers.continuation.finish()
                }
            }
            stopProcessedInput = {
                node.removeTap(onBus: 0)
                engine.stop()
                buffers.continuation.finish()
            }
            try engine.start()
            Task {
                do {
                    for await buffer in buffers.stream {
                        guard captureID == id else { break }
                        let sample = try Self.convert(AVAudioPCMBuffer(copying: buffer), using: converter)
                        if let sample, case .dropped = inputs.continuation.yield(sample) {
                            throw SpeechCaptureError.failed
                        }
                    }
                    inputs.continuation.finish()
                } catch {
                    inputs.continuation.finish(throwing: error)
                }
            }
            observeAudioEngine(id: id, engine: engine)
            return inputs.stream
        } catch {
            stopCaptureInput()
            deactivateAudioSession()
            return nil
        }
    }

    static func convert(_ buffer: AVAudioPCMBuffer, using converter: AVAudioConverter) throws -> AnalyzerInput? {
        guard buffer.format == converter.inputFormat, buffer.format.sampleRate > 0 else {
            throw SpeechCaptureError.failed
        }
        guard buffer.frameLength > 0 else { return nil }
        let target = converter.outputFormat
        let frames = ceil(Double(buffer.frameLength) * target.sampleRate / buffer.format.sampleRate)
        guard let output = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: AVAudioFrameCount(frames)) else {
            throw SpeechCaptureError.failed
        }
        var supplied = false
        var error: NSError?
        let status = converter.convert(to: output, error: &error) { _, state in
            if supplied {
                state.pointee = .noDataNow
                return nil
            }
            supplied = true
            state.pointee = .haveData
            return buffer
        }
        guard status != .error else { throw SpeechCaptureError.failed }
        return output.frameLength > 0 ? AnalyzerInput(buffer: output) : nil
    }

    private func observeAudioEngine(id: UUID, engine: AVAudioEngine) {
        let engineID = ObjectIdentifier(engine)
        let changes = NotificationCenter.default.notifications(named: .AVAudioEngineConfigurationChange)
            .compactMap { $0.object.map { ObjectIdentifier($0 as AnyObject) } }
        let interruptions = NotificationCenter.default.notifications(named: AVAudioSession.didBecomeInactiveNotification)
            .map { _ in () }
        interruptionTasks = [
            Task {
                for await source in changes where source == engineID {
                    guard !Task.isCancelled, captureID == id, !isFinishing else { return }
                    await completeCapture(id: id, error: .failed)
                    return
                }
            },
            Task {
                for await _ in interruptions {
                    guard !Task.isCancelled, captureID == id, !isFinishing else { return }
                    await completeCapture(id: id, error: .failed)
                    return
                }
            }
        ]
    }

    private func configureAudio(for capture: AVCaptureSession, voiceOver: Bool) {
        guard !ProcessInfo.processInfo.isiOSAppOnMac else { return }
        let audio = AVAudioSession.sharedInstance()
        let haptics = audio.allowHapticsAndSystemSoundsDuringRecording
        try? audio.setAllowHapticsAndSystemSoundsDuringRecording(true)
        restoreAudioSettings = {
            try? audio.setAllowHapticsAndSystemSoundsDuringRecording(haptics)
        }

        guard voiceOver else { return }
        let category = audio.category
        let mode = audio.mode
        let options = audio.categoryOptions
        let echo = audio.prefersEchoCancelledInput
        let restoreHaptics = restoreAudioSettings
        let restoreRoute = {
            try? audio.setPrefersEchoCancelledInput(echo)
            try? audio.setCategory(category, mode: mode, options: options)
        }
        // Request acoustic cancellation on routes without the processing engine.
        do {
            try audio.setCategory(
                .playAndRecord,
                mode: .default,
                options: [.defaultToSpeaker, .allowBluetoothHFP, .allowBluetoothA2DP]
            )
            guard audio.isEchoCancelledInputAvailable else {
                restoreRoute()
                return
            }
            try audio.setPrefersEchoCancelledInput(true)
            try audio.setActive(true)
            capture.automaticallyConfiguresApplicationAudioSession = false
            restoreAudioSettings = {
                restoreRoute()
                restoreHaptics?()
            }
        } catch {
            // Preserve native capture on routes that reject the preference.
            restoreRoute()
        }
    }

    private func deactivateAudioSession() {
        announcements = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        restoreAudioSettings?()
        restoreAudioSettings = nil
    }
}
