# Benchmark de transcrição local em português brasileiro

[Português (Brasil)](README.md) · [English](README.en.md) · [Español](README.es.md)

Esta prova de conceito compara quatro motores de transcrição no macOS. Para cada gravação, o FFmpeg gera um WAV mono de 16 kHz e 16 bits, preservando as pausas. O [FluidAudio](https://github.com/FluidInference/FluidAudio) executa a diarização com Community-1 uma vez. A diarização agrupa os intervalos em que cada voz aparece, sem identificar ninguém pelo nome.

A fila executa um motor por vez, nesta ordem.

1. Whisper Large V3 Turbo com whisper.cpp em português.
2. SpeechTranscriber com o recurso pt-BR do macOS.
3. Parakeet PT-BR com codificador INT8 no Core ML.
4. TAGARELA V2 INT8 com ONNX Runtime na CPU e Silero para detectar fala.

O [alinhamento](scripts/alignment.py) atribui cada palavra ou segmento à voz com maior sobreposição de tempo. Empates e vozes simultâneas ficam como `ambíguo`. Trechos sem voz correspondente ficam `sem atribuição`.

## Preparar o ambiente

Use um Mac com Apple Silicon, macOS 26 ou posterior, Swift 6.2 ou posterior, Python 3.12 ou posterior, Git, uv, curl, ffmpeg, ffprobe, sandbox-exec e [whisper-cli](https://github.com/ggml-org/whisper.cpp). Execute em um clone Git, pois a fila registra o commit em uso.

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

A preparação usa a internet para instalar dependências, compilar o executável Swift e obter os modelos. As revisões e os hashes dos pesos adicionais ficam em [models.lock.json](models.lock.json). O macOS gerencia o modelo de fala nativo. A fila bloqueia conexões IP de saída dos processos de inferência.

## Executar com seus próprios arquivos

Use duas gravações autorizadas. Coloque em cada pasta uma faixa final com as vozes misturadas e uma referência para comparação manual. Mantenha os nomes abaixo, adaptando as extensões aos arquivos.

```text
.local/entradas/
  reuniao-01/
    audio.mp4
    referencia.vtt
  reuniao-02/
    audio.m4a
    referencia.docx
```

Se houver várias faixas de áudio, consulte `ffprobe` e salve o índice absoluto da mixagem em `trilha.txt` na mesma pasta. A fila verifica a presença da referência e a estrutura de um eventual DOCX. O texto de referência fica fora dos motores.

```sh
python3 scripts/benchmark.py verificar
python3 scripts/benchmark.py executar --rodada r01
```

Abra `.local/resultados/r01/indice.md`. Cada motor gera `original.json`, `transcricao.json`, `diarizada.json` e `diarizada.md`. Os tempos normalizados estão em milissegundos. A numeração das vozes vale para uma gravação. A avaliação da qualidade exige comparar as saídas com o áudio e a referência separadamente.

- **Tempo isolado** inclui conversão, diarização e um motor. Somar os quatro totais contaria as etapas comuns quatro vezes.
- **RTF** divide o tempo isolado pela duração do áudio. Abaixo de 1, o processamento foi mais rápido que a reprodução.
- **RSS** mede o pico de memória residente do processo filho. Serviços do sistema podem usar memória adicional.

Após uma interrupção, confira `execucao.json` e execute `python3 scripts/benchmark.py retomar --rodada r01`. A fila verifica o ambiente, as gravações e os resultados concluídos antes de retomar. Se mudou o código ou as entradas, escolha outro identificador de rodada. Atualizações do sistema podem alterar os resultados.

## Testes e privacidade

Os testes usam mídia sintética temporária e dispensam os modelos. Os testes de mídia precisam do FFmpeg e do sandbox do macOS.

```sh
python3 -m unittest discover -s tests -v
```

Mantenha gravações, referências, resultados e logs em `.local/`, fora do Git. Os registros podem conter caminhos locais e trechos de fala. Ao relatar problemas, use exemplos sintéticos. O repositório contém o código, os testes, os arquivos de dependências e a documentação.
