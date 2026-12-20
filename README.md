<p align="center"><img src="assets/icon.png" width="96" alt="YT Downloader"></p>

# YT Downloader

App Windows para descarregar vídeos do YouTube em qualquer resolução disponível (144p até 4K/8K) ou só o áudio (MP3, M4A ou WAV). Faz parte do [ShowKit](https://github.com/NunesDanielPT/launcher-catalog).

Criado por **Daniel Nunes** — [github.com/NunesDanielPT](https://github.com/NunesDanielPT)

## Download

Instala pelo **ShowKit** ou descarrega o `YTDownloader-Setup-x.y.z.exe` da [última release](https://github.com/NunesDanielPT/YTdownloader/releases/latest) (Windows 10/11, 64 bits). Não precisa de administrador.

## Como usar

1. Cola o link e carrega em **Analisar**.
2. Escolhe uma linha (vídeo numa resolução, ou áudio) e carrega em **Descarregar** (ou faz duplo clique).
3. Os ficheiros vão para a pasta escolhida (por defeito, `Transferências`).

| Opção | O que faz |
|---|---|
| Preferir H.264 | Até 1080p o YouTube tem H.264, que abre em Premiere, Resolve e TVs. Em 1440p/4K só existe VP9/AV1. |
| Converter para H.264 | Depois de descarregar, converte VP9/AV1 para H.264 (pela placa gráfica — NVIDIA, Intel Quick Sync ou AMD — ou pelo processador, x264). Mais lento. |
| Áudio | MP3 320/256/192/128 kbps com capa e metadados, M4A original (sem reconversão) ou WAV 48 kHz/16 bit para edição. |
| Pré-visualizar | Vê o vídeo (ou ouve o áudio) na qualidade escolhida antes de descarregar. |

Na primeira vez que abre, a app descarrega sozinha para `%LOCALAPPDATA%\YTDownloader\bin`:
- **yt-dlp**: o motor de download
- **Deno**: o yt-dlp precisa dele para resolver os desafios JavaScript do YouTube
- **FFmpeg / ffprobe**: juntam vídeo e áudio e fazem as conversões (~150 MB)

Se já estiverem no PATH, a app usa esses.

### Definições (⚙)
- **Geral**: nome dos ficheiros, o que fazer quando termina, conversão pela placa gráfica (NVIDIA, Intel ou AMD) ou só pelo processador, pasta de destino, versões das ferramentas e atualização automática do yt-dlp (1 vez por dia — o YouTube muda muitas vezes)
- **Atualizações**: ao abrir, a app procura uma versão nova e pergunta se queres atualizar; atualiza-se sozinha e volta a abrir
- **Sobre**: versão, créditos e licenças

Só descarrega o vídeo do link, mesmo que este inclua uma playlist. Usa a app para conteúdo teu, com licença livre, ou que tenhas autorização para descarregar.

## Desenvolvimento

- Só usa a biblioteca padrão do Python (3.10+): `python ytdownloader.py`
- `build.bat` cria `dist\YTDownloader\` e, com o Inno Setup 6 instalado, o instalador em `release\`
- **Releases**: cada push para `main` compila no GitHub Actions; se a versão (`VERSION` em `ytdownloader.py`) ainda não tiver release, publica `vX.Y.Z` com o instalador e as notas do `CHANGELOG.md`
- O `AppId` do Inno Setup (`{8C0C90F5-A46B-4417-8104-2BD3153E2582}`) não deve mudar: é por ele que o ShowKit deteta a app
