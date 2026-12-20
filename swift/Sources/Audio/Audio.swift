import Foundation
import FluidAudio

struct Turn: Codable {
    let speaker: String
    let start: Float
    let end: Float
}

@main
struct Audio {
    static func main() async {
        do {
            try await run()
        } catch {
            FileHandle.standardError.write(Data("\(error)\n".utf8))
            exit(1)
        }
    }

    static func run() async throws {
        let args = CommandLine.arguments
        guard args.count >= 2 else { exit(2) }
        if args[1] == "install" || args[1] == "check" {
            _ = try await appleModule(install: args[1] == "install")
            print("pt_BR disponível")
            return
        }
        guard args.count == 5 else { exit(2) }
        let base = URL(fileURLWithPath: args[2], isDirectory: true)
        let input = URL(fileURLWithPath: args[3])
        let output = URL(fileURLWithPath: args[4])
        let clock = ProcessInfo.processInfo.systemUptime
        func loaded() {
            print("load_seconds=\(ProcessInfo.processInfo.systemUptime - clock)")
        }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        let data: Data
        switch args[1] {
        case "diarizacao":
            let manager = try localDiarizer(base.appendingPathComponent("speaker-diarization-coreml"))
            loaded()
            let result = try await manager.process(input)
            data = try encoder.encode(result.segments.map {
                Turn(speaker: $0.speakerId, start: $0.startTimeSeconds, end: $0.endTimeSeconds)
            })
        case "apple-pt-br":
            let module = try await appleModule(install: false)
            loaded()
            data = try encoder.encode(await recognizeApple(module, file: input))
        case "parakeet-pt-br":
            let models = try AsrModels.loadLocal(from: base.appendingPathComponent("parakeet-tdt-0.6b-v3"),
                                                 version: .v3, encoderPrecision: .int8)
            let manager = AsrManager(config: ASRConfig(parallelChunkConcurrency: 1))
            try await manager.loadModels(models)
            var state = try TdtDecoderState(decoderLayers: models.version.decoderLayers)
            loaded()
            let result = try await manager.transcribe(input, decoderState: &state)
            data = try encoder.encode(result)
        default:
            exit(2)
        }
        try data.write(to: output, options: .atomic)
    }
}
