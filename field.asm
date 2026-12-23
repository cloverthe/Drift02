format MS64 COFF
section '.text' code readable executable
public sad16
public sad32
public sad64
public patch8
; Windows x64, two byte pointers and number of whole vector bytes.
; VEX / EVEX encodings keep this compatible with FASM 1.69.
sad64:
 pxor xmm2,xmm2
 db 0C5h,0F8h,77h ; vzeroupper
.loop:
 db 62h,0F1h,7Fh,48h,6Fh,01h ; vmovdqu8 zmm0,[rcx]
 db 62h,0F1h,7Dh,48h,0F6h,02h ; vpsadbw zmm0,zmm0,[rdx]
 db 62h,0F1h,0EDh,48h,0D4h,0D0h ; vpaddq zmm2,zmm2,zmm0
 add rcx,64
 add rdx,64
 sub r8,64
 jnz .loop
 db 62h,0F3h,0FDh,48h,3Bh,0D0h,01h ; vextracti64x4 ymm0,zmm2,1
 db 0C5h,0EDh,0D4h,0D0h ; vpaddq ymm2,ymm2,ymm0
 jmp fold256
sad32:
 db 0C5h,0EDh,0EFh,0D2h ; vpxor ymm2,ymm2,ymm2
.loop:
 db 0C5h,0FEh,6Fh,01h ; vmovdqu ymm0,[rcx]
 db 0C5h,0FDh,0F6h,02h ; vpsadbw ymm0,ymm0,[rdx]
 db 0C5h,0EDh,0D4h,0D0h
 add rcx,32
 add rdx,32
 sub r8,32
 jnz .loop
fold256:
 db 0C4h,0E3h,7Dh,39h,0D0h,01h ; vextracti128 xmm0,ymm2,1
 db 0C5h,0E9h,0D4h,0D0h
 db 0C5h,0F8h,77h
 jmp fold128
sad16:
 pxor xmm2,xmm2
.loop:
 movdqu xmm0,[rcx]
 movdqu xmm1,[rdx]
 psadbw xmm0,xmm1
 paddq xmm2,xmm0
 add rcx,16
 add rdx,16
 sub r8,16
 jnz .loop
fold128:
 movhlps xmm0,xmm2
 paddq xmm2,xmm0
 movq rax,xmm2
 ret
; 8x8 matching cost, R8 = row stride
patch8:
 pxor xmm2,xmm2
 mov eax,8
.loop:
 movq xmm0,[rcx]
 movq xmm1,[rdx]
 psadbw xmm0,xmm1
 paddq xmm2,xmm0
 add rcx,r8
 add rdx,r8
 dec eax
 jnz .loop
 movd eax,xmm2
 ret
