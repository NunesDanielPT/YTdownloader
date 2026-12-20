# YT Downloader — novidades

## 1.3.0

- A conversão para H.264 usa agora a placa gráfica de qualquer marca: NVIDIA, Intel (Quick Sync) ou AMD. Se nenhuma servir, faz pelo processador (x264), como antes

## 1.2.0

- Novo logótipo e cor vermelha
- **Definições** (botão ⚙ no topo), com três separadores:
  - **Geral**: nome dos ficheiros (título, canal, data), o que fazer quando termina (aviso, abrir a pasta ou nada), conversão para H.264 pela NVIDIA ou só pelo processador, pasta de destino, versões das ferramentas e atualização automática do yt-dlp
  - **Atualizações**: versão instalada, procurar atualizações ao abrir e botão para procurar agora
  - **Sobre**: logótipo, versão, criado por Daniel Nunes e as licenças das ferramentas usadas
- Ao abrir, se houver versão nova, aparece um aviso com **Atualizar agora** / **Mais tarde**; a atualização instala-se sozinha e a app volta a abrir
- O yt-dlp atualiza-se sozinho uma vez por dia (pode desligar-se nas definições)

## 1.1.0

- Miniatura do vídeo, com título, canal, duração, visualizações e data
- Botão **Pré-visualizar**: abre o vídeo numa janela na qualidade escolhida (ou só o áudio, com forma de onda), sem descarregar. Espaço pausa, F ecrã inteiro, Esc fecha
- Botão **Abrir no browser**
- A pré-visualização usa o FFplay; quem já tinha a 1.0.0 pode ter de descarregar o pacote do FFmpeg mais uma vez (a app pergunta)

## 1.0.0

- Primeira versão
- Analisa o link e mostra todas as resoluções disponíveis (144p até 4K/8K), com codec, FPS e tamanho estimado
- Vídeo em MP4, com preferência por H.264 (compatível com Premiere, Resolve e TVs) e conversão opcional de VP9/AV1 para H.264 (NVENC ou x264)
- Áudio em MP3 (320/256/192/128 kbps, com capa e metadados), M4A original ou WAV 48 kHz/16 bit
- Na primeira utilização descarrega sozinho o yt-dlp, o Deno e o FFmpeg; botão para atualizar o yt-dlp
