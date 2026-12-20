import Foundation
import FluidAudio
import CoreML

// Construct from pinned files. FluidAudio's prepareModels can contact the hub
// and attempt a fresh download on failure, even with a custom cache directory.
func localDiarizer(_ folder: URL) throws -> OfflineDiarizerManager {
    func model(_ name: String, _ units: MLComputeUnits = .all) throws -> MLModel {
        let config = MLModelConfiguration()
        config.computeUnits = units
        return try MLModel(contentsOf: folder.appendingPathComponent(name + ".mlmodelc"),
                           configuration: config)
    }
    let params = try Data(contentsOf: folder.appendingPathComponent("plda-parameters.json"))
    guard let root = try JSONSerialization.jsonObject(with: params) as? [String: Any],
          let tensors = root["tensors"] as? [String: Any],
          let psi = tensors["psi"] as? [String: Any],
          let b64 = psi["data_base64"] as? String,
          let bytes = Data(base64Encoded: b64), bytes.count == 128 * 4 else {
        throw NSError(domain: "PLDA psi inválido", code: 1)
    }
    let values = bytes.withUnsafeBytes { raw in
        stride(from: 0, to: raw.count, by: 4).map {
            Double(raw.loadUnaligned(fromByteOffset: $0, as: Float.self))
        }
    }
    let manager = OfflineDiarizerManager()
    manager.initialize(models: try OfflineDiarizerModels(
        segmentationModel: model("Segmentation"), fbankModel: model("FBank", .cpuOnly),
        embeddingModel: model("Embedding"), pldaRhoModel: model("PldaRho"),
        pldaPsi: values, compilationDuration: 0))
    return manager
}
