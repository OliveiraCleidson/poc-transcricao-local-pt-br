"""Worker isolated from the queue. ASR timestamps are relative to each VAD window."""
from dataclasses import asdict
import json
import sys
import time

import onnx_asr
import onnxruntime

from models import MODELS


def main(audio, output):
    start = time.monotonic()
    opts = onnxruntime.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    opts.use_deterministic_compute = True
    runtime = dict(providers=['CPUExecutionProvider'], sess_options=opts)
    model = onnx_asr.load_model('nemo-conformer-tdt', MODELS / 'tagarela',
                                quantization='int8', **runtime)
    vad = onnx_asr.load_vad('silero', MODELS / 'silero', **runtime)
    pipeline = model.with_timestamps().with_vad(vad, max_speech_duration_s=20)
    print('load_seconds=', time.monotonic() - start, sep='')
    segments = [asdict(row) for row in pipeline.recognize(audio)]
    with open(output, 'w') as f:
        json.dump(segments, f, ensure_ascii=False)


if __name__ == '__main__':
    main(*sys.argv[1:])
