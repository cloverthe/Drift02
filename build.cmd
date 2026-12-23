@echo off
fasm field.asm field.obj || exit /b 1
gcc -O3 -Wall -shared -static -s field.c field.obj -o field.dll || exit /b 1
