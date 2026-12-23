DRIFT 02    /    Windows x64    /    H.264 + AAC

Extract the complete folder and run Drift.cmd. For diagnostics use python drift.py.
Requires 64-bit Python 3.10+ with Tk and FFmpeg with libx264, AAC and ffprobe
in PATH or beside drift.py. No pip dependencies. The compiled DLL is included.

Ctrl+O       Pick one or more local SDR videos
Analyze      Inspect the settings without saving an MP4
Ctrl+Enter   Run a fresh analysis and encode each file
Esc          Stop the queue and discard the unfinished output

Limit is per file in MiB (1 MiB = 1,048,576 bytes). Originals stay intact.
Outputs use .discord.mp4 with a numeric suffix on collision. The first video
and first audio stream are used. No subtitle transfer or HDR tone mapping.
Use Detail for text or Motion for action. Under Advanced, 1080p limits the
frame to 1920x1080 or 1080x1920. FPS is a ceiling. Auto AAC may drop sound
on very tight budgets. Choose a fixed rate to keep sound, or 0 to mute.
Disable Auto-crop for subtitles near black bars. The estimator can trim dark
edges. Queue settings are captured when you start.

SIGNAL
The five green tiles show normalized grayscale samples near 10/30/50/70/90%.
Bars plot differences between adjacent frames in each burst. Tiles use a fixed
16:9 analysis grid regardless of original shape. Output preserves aspect ratio
up to pixel rounding. The idle waveform is decorative.

field.asm   Win64 COFF. SSE2 patch matching and SAD with SSE2, AVX2, AVX-512BW.
field.c     CPU dispatch, 256-bin Shannon entropy, Sobel magnitude, orthonormal
            8x8 DCT high-frequency AC fraction (u+v >= 5), integer motion search
            +/-4 pixels on sampled 8x8 blocks, mean nonoverlapping 8x8 SSIM.
drift.py    Sampling, search, encoding and Tk UI.

Five bursts of up to 8 frames at 12 Hz feed upper-quartile feature estimates.
Motion is block displacement on the 256x144 grid, not camera speed.
The default Evolution mode tests up to eight actual x264 encodes on the same
clip (up to 1.6 s near the second most active burst by average temporal SAD).
Four seed geometries compete. Two rounds recombine the best two candidates'
scale and FPS with deterministic mutation. Fitness combines luma SSIM at
256x144 / 24 fps with penalties for predicted loss and trial size overshoot.
These are proxies. A short veryfast trial cannot predict every scene or
guarantee maximum visual quality. Disable Evolution for faster analysis.
Final export uses the selected preset and two passes, with up to four attempts
to meet the exact size ceiling. A retry adjusts bitrate without rerunning search.

BUILD & CHECK
Run build.cmd in this folder with FASM and MinGW-w64 GCC on PATH.
Tested with FASM 1.69.35 and GCC 14.2.0. No assembler includes required.
python verify.py    SIMD, image metrics, live previews, search and cancellation
python check.py     two end-to-end video exports, audio, size and decoding
Window size and maximized state are stored in %LOCALAPPDATA%\Drift\window.json on close.
