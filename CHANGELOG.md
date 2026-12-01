# YT Downloader — novidades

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
