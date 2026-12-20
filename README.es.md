# Prueba de transcripción local en portugués de Brasil

[Português (Brasil)](README.md) · [English](README.en.md) · [Español](README.es.md)

Esta prueba de concepto compara cuatro motores de transcripción en macOS. Para cada grabación, FFmpeg genera un WAV mono de 16 kHz y 16 bits y conserva las pausas. [FluidAudio](https://github.com/FluidInference/FluidAudio) ejecuta la diarización con Community-1 una sola vez. La diarización agrupa los intervalos en los que aparece cada voz sin identificar a nadie por su nombre.

La cola ejecuta un motor a la vez, en este orden.

1. Whisper Large V3 Turbo mediante whisper.cpp con el portugués seleccionado.
2. SpeechTranscriber con los recursos de voz pt-BR de macOS.
3. Parakeet PT-BR con codificador INT8 en Core ML.
4. TAGARELA V2 INT8 con ONNX Runtime en la CPU y Silero para detectar el habla.

El [código de alineación](scripts/alignment.py) asigna cada palabra o segmento a la voz con la que coincide durante más tiempo. Los empates y las voces simultáneas reciben la etiqueta `ambíguo` (ambiguo). Los fragmentos sin voz correspondiente quedan `sem atribuição` (sin asignar).

## Preparar el entorno

Usa un Mac con Apple Silicon, macOS 26 o posterior, Swift 6.2 o posterior, Python 3.12 o posterior, Git, uv, curl, ffmpeg, ffprobe, sandbox-exec y [whisper-cli](https://github.com/ggml-org/whisper.cpp). Trabaja en un clon de Git porque la cola registra el commit actual. Los comandos, los nombres de archivo y las etiquetas de los resultados están en portugués.

```sh
git clone https://github.com/OliveiraCleidson/poc-transcricao-local-pt-br.git
cd poc-transcricao-local-pt-br
mkdir -p "$HOME/whisper-models"
model="$HOME/whisper-models/ggml-large-v3-turbo.bin"
if [ ! -f "$model" ]; then
  curl -fL 'https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-large-v3-turbo.bin' -o "$model"
fi
echo "1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69  $model" | shasum -a 256 -c - &&
  python3 scripts/benchmark.py preparar
```

La preparación usa internet para instalar dependencias, compilar el ejecutable de Swift y descargar los modelos. [models.lock.json](models.lock.json) fija las revisiones y los hashes de los pesos adicionales. macOS gestiona su modelo de voz nativo. La cola bloquea las conexiones IP salientes de los procesos de inferencia.

## Ejecutar con tus propios archivos

Usa dos grabaciones autorizadas. En cada carpeta coloca una mezcla final con todas las voces en una pista y una transcripción de referencia para la comparación manual. Mantén los nombres siguientes y adapta las extensiones a tus archivos.

```text
.local/entradas/
  reuniao-01/
    audio.mp4
    referencia.vtt
  reuniao-02/
    audio.m4a
    referencia.docx
```

Si hay varias pistas de audio, consulta `ffprobe` y escribe el índice absoluto de la mezcla en `trilha.txt` en la misma carpeta. La cola comprueba que exista la referencia y verifica la estructura del contenedor si es un DOCX. Los motores nunca reciben el texto de referencia.

```sh
python3 scripts/benchmark.py verificar
python3 scripts/benchmark.py executar --rodada r01
```

Abre `.local/resultados/r01/indice.md`. Cada motor genera `original.json`, `transcricao.json`, `diarizada.json` y `diarizada.md`. Los tiempos normalizados están en milisegundos. La numeración de las voces solo es válida dentro de cada grabación. Evalúa la calidad por separado comparando los resultados con el audio y la referencia.

- **Tiempo por separado** incluye la conversión, la diarización y un motor. Sumar los cuatro totales contaría cuatro veces los pasos comunes.
- **RTF** divide el tiempo por separado entre la duración del audio. Un valor inferior a 1 indica que el procesamiento fue más rápido que la reproducción.
- **RSS** mide el pico de memoria residente del proceso hijo. Los servicios del sistema pueden usar memoria adicional.

Tras una interrupción, consulta `execucao.json` y ejecuta `python3 scripts/benchmark.py retomar --rodada r01`. Antes de reanudar la cola, el programa verifica el entorno, las grabaciones y los resultados completados. Si cambias el código o las entradas, usa otro identificador de ejecución. Las actualizaciones del sistema pueden alterar los resultados.

## Pruebas y privacidad

Las pruebas usan archivos sintéticos temporales y no requieren modelos. Las pruebas de audio necesitan FFmpeg y el sandbox de macOS.

```sh
python3 -m unittest discover -s tests -v
```

Guarda las grabaciones, las referencias, los resultados y los registros en `.local/`, fuera de Git. Los registros pueden contener rutas locales y fragmentos de conversaciones. Usa ejemplos sintéticos para informar de problemas. El repositorio contiene el código, las pruebas, los archivos de dependencias y la documentación.
