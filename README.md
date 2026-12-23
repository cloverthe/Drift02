# Drift 02

**Fit a video under a file size limit.** Pick a target in MiB and tell Drift whether to favor fine detail or smooth motion. It tests short clips, chooses a resolution and frame rate, then checks the final MP4 against your limit.

**Windows x64** · **H.264 + AAC** · **Python / C / FASM** · **Local processing**

<p align="center">
  <img src="docs/result.png" width="730" alt="Drift encoding an eight-second Mandelbrot zoom to 0.496 MiB under a 0.5 MiB limit">
</p>

## Quick start

1. Install **64-bit Python 3.10+** with Tk and **FFmpeg** with libx264, AAC and ffprobe. Put `ffmpeg.exe` and `ffprobe.exe` on your PATH or beside `drift.py`. The repository includes `field.dll`. No pip packages are required.
2. Run `Drift.cmd` and press **Ctrl+O** to select one or more local videos.
3. Enter a **Limit** in MiB per file. Choose **Balanced** for mixed footage, **Detail** for small text or **Motion** for fast action.
4. Click **Analyze** to preview the proposed settings, or press **Ctrl+Enter** to encode immediately. **Esc** stops the queue.

Drift writes `clip.discord.mp4` next to the original unless you select another output folder. It adds a number if the name is taken. Your originals stay intact.

> **Size units** — One MiB is 1,048,576 bytes. For a service that accepts exactly 10,000,000 bytes, enter **9.53 MiB**.

## How Drift chooses settings

| Analysis | Advanced settings |
| :---: | :---: |
| [![Five sampled frames and the analysis log](docs/analysis.png)](docs/analysis.png) | [![Frame size, FPS, AAC, x264 preset and Evolution controls](docs/advanced.png)](docs/advanced.png) |

**Sample.** Drift reads up to eight frames at each of five points in the video. The bars under the thumbnails show how much brightness changes between adjacent frames.

**Search.** Evolution compares up to eight trial encodes of the same short scene. It starts with four candidates, then recombines and varies the resolution and frame rate of the strongest pairs over two more rounds. Disable Evolution for faster analysis.

**Export.** Drift reserves 3.5% of the budget and deducts the audio bitrate. It runs two-pass x264 and checks the actual byte count. If necessary, it lowers the video bitrate and retries, up to four attempts in total.

### Example · 8 seconds, 960 × 540, 30 fps

With a **0.5 MiB** limit, Drift selected **452 × 254 at 30 fps**. The output measured **0.496 MiB**. These are three of the eight trials from the run shown above.

| Trial | Frame size | FPS | Luma SSIM |
| --- | ---: | ---: | ---: |
| Original geometry | 960 × 540 | 30 | 0.9193 |
| Highest sample SSIM | 416 × 234 | 30 | 0.9862 |
| **Selected** | **452 × 254** | **30** | **0.9860** |

The selected trial kept about 18% more pixels than the highest-SSIM trial at a cost of 0.0002 in sample SSIM. The ranking also accounts for resolution loss, dropped frames and size overshoot. Scores come from up to 1.6 seconds of luma at 256 × 144 and 24 fps. Fine text, color differences and brief scenes elsewhere can escape this comparison.

## Inside field.dll

FFmpeg decodes the video. The native library measures grayscale frames. Python uses those measurements to rank candidates and coordinate the export.

| Native function | What it measures |
| --- | --- |
| `features` | Shannon entropy, mean Sobel gradient magnitude and high-frequency energy share from an 8 × 8 DCT |
| `flow` | Mean displacement of sampled 8 × 8 blocks within a ±4 pixel search radius |
| `ssim` | Structural similarity over non-overlapping 8 × 8 blocks |
| `sad`, `distance_bytes` | Sum of absolute byte differences for spatial and temporal comparisons |
| `lanes` | Available vector width in bytes, selected at runtime |

[**field.asm**](field.asm) implements SSE2 patch matching and SAD kernels for SSE2, AVX2 and AVX-512BW. [**field.c**](field.c) selects the CPU path, handles leftover bytes and implements the image metrics. [**drift.py**](drift.py) contains the search, encoder and Tk interface.

<details>
<summary><strong>Build and test on Windows</strong></summary>

Close Drift before rebuilding the DLL. Put FASM and MinGW-w64 GCC on PATH. The included build was tested with FASM 1.69.35 and GCC 14.2.0.

```bat
build.cmd
python verify.py
python check.py
python window_test.py
```

The tests cover SIMD kernels, analysis and export after a restart, cancellation, output size, decoding, audio and window restoration.

</details>

## Practical limits

- Drift uses the first video stream excluding cover art and the first audio track. Separate subtitle tracks are omitted. Use SDR footage. There is no HDR tone mapping.
- Auto AAC may drop sound under a very tight limit. Select a fixed audio bitrate when sound matters. Set it to zero to mute.
- Disable auto-crop if important captions sit in black bars. The FPS and frame settings are ceilings.
- Drift remembers the window size and maximized state in `%LOCALAPPDATA%\Drift\window.json`.

For the interactive bitrate calculator and full guide, open **[docs/guide.html](docs/guide.html)** locally after cloning or extracting the repository. A [plain-text reference](docs/quickstart.txt) is also included.
