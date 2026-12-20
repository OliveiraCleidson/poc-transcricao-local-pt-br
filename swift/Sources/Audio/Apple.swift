import AVFoundation
import Foundation
import Speech

struct AppleSpan: Codable {
    let text: String
    let start: Double
    let end: Double
}

struct AppleResult: Codable {
    let text: String
    let spans: [AppleSpan]
}

func appleModule(install: Bool) async throws -> SpeechTranscriber {
    let module = SpeechTranscriber(locale: Locale(identifier: "pt_BR"),
        transcriptionOptions: [], reportingOptions: [], attributeOptions: [.audioTimeRange])
    if install, let request = try await AssetInventory.assetInstallationRequest(supporting: [module]) {
        try await request.downloadAndInstall()
    }
    guard await SpeechTranscriber.installedLocales.contains(where: { $0.identifier == "pt_BR" }) else {
        throw NSError(domain: "Apple pt_BR ausente", code: 1)
    }
    return module
}

func recognizeApple(_ module: SpeechTranscriber, file: URL) async throws -> [AppleResult] {
    let analyzer = SpeechAnalyzer(modules: [module])
    let source = try AVAudioFile(forReading: file)
    try await analyzer.start(inputAudioFile: source, finishAfterFile: true)
    var output: [AppleResult] = []
    for try await result in module.results where result.isFinal {
        var spans: [AppleSpan] = []
        for run in result.text.runs {
            let text = String(result.text[run.range].characters)
            if let time = run.audioTimeRange {
                spans.append(AppleSpan(text: text, start: time.start.seconds, end: time.end.seconds))
            }
        }
        let text = String(result.text.characters)
        if spans.map(\.text).joined() != text {
            spans = [AppleSpan(text: text, start: result.range.start.seconds, end: result.range.end.seconds)]
        }
        output.append(AppleResult(text: text, spans: spans))
    }
    return output
}
