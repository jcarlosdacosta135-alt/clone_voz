<h1 align="center">🎙️ Clonar voz</h1>

<p align="center">
  Clonagem de voz e texto para voz <b>100% local</b>, com interface web.<br>
  Funciona igual em <b>CPU</b> e em <b>GPU</b>. Nada sai do seu computador.
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="Windows / Linux / macOS" src="https://img.shields.io/badge/SO-Windows%20%7C%20Linux%20%7C%20macOS-0078D6">
  <img alt="Licença MIT" src="https://img.shields.io/badge/Licencia-MIT-green">
  <img alt="Sem conexão" src="https://img.shields.io/badge/Privacidade-sin%20conexi%C3%B3n-7c5cff">
</p>

<p align="center">
  <img src="docs/capturas/05-resultado.png" alt="Interface do clonador de voz" width="100%">
</p>

---

Grave ou envie **10 segundos** de uma voz, escreva um texto e obtenha esse texto
falado com essa mesma voz. Todo o processo ocorre na sua máquina: não há API, não
há conta, não há upload de áudio para nenhum servidor.

Por baixo usa o modelo [**Qwen3-TTS-12Hz-1.7B**](https://huggingface.co/ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF)
em formato GGUF, executado com [**llama.cpp**](https://github.com/ggml-org/llama.cpp).

### O que traz

- 🎤 **Clonagem por amostra** — grave do navegador ou envie um arquivo
- 🌍 **10 idiomas** — espanhol, inglês, chinês, alemão, italiano, português, japonês, coreano, francês e russo
- ⚡ **CPU e GPU** — escolha o modo em cada geração; detecta e prioriza a GPU dedicada
- 📚 **Biblioteca de vozes** — salva as vozes e reutilize-as
- 📄 **Textos longos** — são divididos por frases, sintetizados e unidos automaticamente
- 📊 **Progresso ao vivo** — barra, bloco atual e o log do llama.cpp
- 💾 **Histórico** — tudo gerado fica com player e download
- 🔒 **Sem conexão** — após a instalação funciona com o Wi-Fi desligado

---

## 📦 Instalação passo a passo

> Os pesos do modelo (~1,5 GB) **não vêm no repositório**.
> A aplicação baixa no primeiro início.

### Passo 1 — Instalar Python 3.10 ou superior

Baixe em [python.org/downloads](https://www.python.org/downloads/).

> ⚠️ **No Windows, marque a caixa «Add python.exe to PATH»** durante a
> instalação. É o erro mais comum.

Verifique se ficou correto:

```bash
python --version
```

### Passo 2 — Instalar llama.cpp

É o motor que executa o modelo. **É necessário a build b10500 ou superior**:
o suporte a Qwen3-TTS foi adicionado em agosto de 2026 e as versões anteriores
não funcionam.

**Windows**

```bash
winget install ggml.llamacpp
```
Caso o comando anterior não funcione, use

```bash
winget install --id ggml.llamacpp --source winget
```

**macOS**

```bash
brew install llama.cpp
```

**Linux** — baixe um binário das
[releases oficiais](https://github.com/ggml-org/llama.cpp/releases) ou compile.

Verifique a versão:

```bash
llama-tts --version
```

### Passo 3 — Instalar ffmpeg

Converte o áudio de referência para o formato esperado pelo modelo. Sem ele só
será possível enviar `.wav` e `.mp3`, e a gravação do navegador não funcionará.

```bash
winget install Gyan.FFmpeg
```

<sub>macOS: <code>brew install ffmpeg</code> · Linux: <code>sudo apt install ffmpeg</code></sub>

### Passo 4 — Baixar este repositório

```bash
git clone https://github.com/jceronch1/Clonar-voz.git
cd Clonar-voz
```

<sub>Sem git: botão verde <b>Code → Download ZIP</b> e descompacte.</sub>

### Passo 5 — Iniciar

**Windows** — clique duplo em **`iniciar.bat`**

**Linux / macOS**

```bash
chmod +x iniciar.sh && ./iniciar.sh
```

O lançador instala as dependências do Python, verifica o llama.cpp e oferece
baixar o modelo. Quando terminar, abre <http://127.0.0.1:8080>.

### Passo 6 — Baixar o modelo

Se não fez no passo anterior, a web recebe você com este painel:

<p align="center">
  <img src="docs/capturas/02-descarga-modelo.png" alt="Painel de download do modelo" width="100%">
</p>

Escolha a quantização e clique em **Baixar agora**. São dois arquivos:

| Arquivo | Tamanho | Para quê |
|---|---|---|
| `Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf` | 1,04 GB | gera os tokens de áudio |
| `mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf` | 446 MB | vocoder: converte esses tokens em som |

**São necessários os dois.** O download é retomável e verifica o SHA-256 ao
terminar. Pelo terminal é a mesma coisa:

```bash
python descargar_modelo.py
```

```bash
python descargar_modelo.py --modelo Q8_0 --mmproj bf16
```

---

## ▶️ Como usar

### 1. Escolha uma voz

<p align="center">
  <img src="docs/capturas/06-grabar.png" alt="Gravadora de voz de referência" width="100%">
</p>

Grave pelo microfone ou envie um arquivo. Para a clonagem sair bem:

- **10-15 segundos** de uma única pessoa falando
- Sem música de fundo, sem ruído, sem eco
- Preencha a transcrição: é opcional, mas melhora a semelhança

Sem voz de referência, o modelo usa sua voz padrão.

### 2. Escreva o texto e gere

Escolha idioma e modo de computação, e clique em **Gerar áudio** (ou `Ctrl + Enter`).
Você verá o progresso bloco a bloco e o log do llama.cpp ao vivo:

<p align="center">
  <img src="docs/capturas/04-generando.png" alt="Geração em andamento" width="100%">
</p>

O resultado aparece com player e botão de download, e fica salvo no
histórico.

---

## ⚡ CPU e GPU

No menu suspenso **Processamento**:

| Opção | Quando usar |
|---|---|
| **Automático** | padrão: pega a melhor GPU detectada |
| **GPU específica** | se tiver várias; a marcada com ★ é a recomendada |
| **Apenas CPU** | equipamentos sem GPU, ou se Vulkan/CUDA der problemas |

A aplicação **prioriza a GPU dedicada sobre a integrada**. É importante:
llama.cpp por padrão costuma pegar a primeira que encontra, que em muitos
notebooks é a integrada.

### O detalhe que multiplica o desempenho por 15

Não basta com `-ngl 99`. Se o **vocoder** (o `mmproj`) não for baixado também na
GPU, fica na CPU e vira o gargalo. Esta app
sempre passa `-mmdev` junto com `--device`:

```bash
# GPU
llama-tts -m modelo/Qwen3-TTS-...gguf -mm modelo/mmproj-...gguf \
  -p "texto" --tts-lang es --tts-speaker-file voces/<id>/referencia.wav \
  -o saida.wav -ngl 99 --device Vulkan1 -mmdev Vulkan1

# CPU
llama-tts ... -ngl 0 --device none --no-mmproj-offload
```

Medido com a mesma frase de ~4 segundos em um notebook com RTX 4070 (Vulkan):

| Modo | Total | Vocoder |
|---|---:|---:|
| GPU **com** `-mmdev` | **1,9 s** | 0,14 s |
| GPU sem `-mmdev` | 29,7 s | 23,6 s |
| Apenas CPU (16 threads) | 4,7 s | 2,2 s |

Mesmo em CPU pura é perfeitamente utilizável.

---

## ⚙️ Ajustes avançados

<p align="center">
  <img src="docs/capturas/03-ajustes.png" alt="Ajustes avançados" width="100%">
</p>

| Ajuste | O que faz |
|---|---|
| **Temperatura** | baixa (0,6) = voz estável e fiel · alta (1,1) = mais expressiva |
| **Top-P / Top-K** | diversidade da amostragem |
| **Semente** | fixe para reproduzir exatamente a mesma saída |
| **Caracteres por bloco** | blocos curtos = mais estável · longos = melhor entonação |
| **Pausa entre blocos** | silêncio inserido nas junções |
| **Máx. frames por bloco** | teto de áudio por bloco (12 frames = 1 segundo) |
| **Threads de CPU** | 0 = automático |

«Salvar como padrões» grava em `config.json`.

---

## 📁 Estrutura

```
Clonar-voz/
├── app.py                 servidor web (FastAPI) e lançador do llama-tts
├── descargar_modelo.py    download retomável dos .gguf do Hugging Face
├── iniciar.bat            inicialização no Windows
├── iniciar.sh             inicialização no Linux e macOS
├── requirements.txt
├── modelo/                aqui caem os .gguf (não vão no repo)
├── voces/                 biblioteca de vozes (cria sozinha)
├── salidas/               áudios gerados (cria sozinha)
├── static/                interface web
└── docs/capturas/         capturas do README
```

`config.json` é criado ao salvar ajustes. Aceita caminhos manuais em `binario`,
`modelo` e `mmproj` se quiser apontar para outra instalação do llama.cpp ou outra
quantização. Vazio = detecção automática.

---

## 🔌 API

O servidor expõe uma API caso queira automatizar:

| Método | Rota | Para quê |
|---|---|---|
| `GET` | `/api/estado` | binário, modelo, GPUs detectadas, configuração |
| `GET` | `/api/modelo/catalogo` | quantizações disponíveis no Hugging Face |
| `POST` | `/api/modelo/descargar` | inicia o download do modelo |
| `GET` | `/api/modelo/progreso` | progresso do download (SSE) |
| `GET` `POST` `DELETE` | `/api/voces` | biblioteca de vozes |
| `POST` | `/api/generar` | lança uma síntese, retorna o id da tarefa |
| `GET` | `/api/tarea/{id}/eventos` | progresso e log ao vivo (SSE) |
| `POST` | `/api/tarea/{id}/cancelar` | interrompe a geração |
| `GET` `DELETE` | `/api/salidas` | histórico de áudios |

```bash
curl -X POST http://127.0.0.1:8080/api/generar \
  -H "Content-Type: application/json" \
  -d '{"texto":"Olá mundo","idioma":"es","dispositivo":"auto"}'
```

---

## 🛠️ Problemas frequentes

**«Seu llama.cpp não suporta Qwen3-TTS»**
Sua build é anterior ao suporte. `winget upgrade ggml.llamacpp` e reinicie.

**«Não se encontra llama-tts»**
Não está no PATH. Feche e reabra o terminal após instalar, ou coloque o caminho
completo em `config.json` → `"binario"`.

**Vai muito lento mesmo tendo GPU**
Verifique se não está selecionada a gráfica integrada: escolha a marcada com ★
em **Processamento**.

**O download do modelo foi interrompido**
Lance novamente: continua de onde parou, não começa do zero.

**A gravação do microfone não salva**
Falta ffmpeg (o navegador grava em WebM). Instale e reinicie o servidor.

**A voz clonada não parece**
Referência mais longa (10-15 s), limpa e de uma única pessoa; preencha a
transcrição e baixe a temperatura para 0,6-0,7.

**A porta 8080 está ocupada**
A app busca sozinha a próxima livre. Veja no console ao iniciar.

---

## ⚖️ Uso responsável

Clonar a voz de uma pessoa sem permissão é **ilegal em muitos países** e, em
qualquer caso, um abuso. Use apenas vozes próprias ou com consentimento explícito.
Não use para se passar por outras pessoas, enganar ou assediar.

---

## 🙏 Créditos

- [Qwen3-TTS](https://huggingface.co/ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF) — modelo, pela equipe Qwen da Alibaba, em GGUF pelo ggml-org
- [llama.cpp](https://github.com/ggml-org/llama.cpp) — motor de inferência
- [Suporte de Qwen3-TTS no llama.cpp](https://github.com/ggml-org/llama.cpp/pull/26254) — PR de ngxson

Código sob licença [MIT](LICENSE). Os pesos do modelo têm licença própria.
