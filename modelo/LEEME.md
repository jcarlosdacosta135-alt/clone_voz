# Pasta do modelo

Aqui vão os **dois** arquivos `.gguf` que a aplicação precisa. Eles não estão no
repositório porque pesam cerca de 1,5 GB.

| Arquivo | O que é |
|---|---|
| `Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf` | o modelo de linguagem que produz os tokens de áudio |
| `mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf` | o projetor/vocoder que converte esses tokens em som |

**Os dois são necessários.** Sem o `mmproj`, o `llama-tts` carrega o modelo mas não
gera nenhum áudio.

## Como obtê-los

Qualquer uma dessas três vias deixa os arquivos nesta mesma pasta:

1. `iniciar.bat` (Windows) ou `./iniciar.sh` (Linux/macOS) oferece-os ao iniciar.
2. `python descargar_modelo.py` a partir do terminal.
3. O painel «Primeiro arranque» que aparece na própria web.

O download é retomável e verifica o SHA-256 de cada arquivo ao terminar.

## Download manual

Se preferir baixá-los manualmente, estão em
<https://huggingface.co/ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF/tree/main>.
Deixe-os nesta pasta exatamente como estão, sem renomeá-los.

Há outras quantizações disponíveis (Q8_0 e BF16, com um pouco mais de qualidade e mais
peso). A aplicação detecta automaticamente qualquer par modelo + `mmproj-*`
que encontrar aqui.
