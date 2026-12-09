# Infinity CPU image without CTranslate2.
#
# The image's ctranslate2 wheel needs an executable stack, which some kernels
# refuse (seen on Docker Desktop for Apple Silicon, where this amd64-only image
# runs under emulation): Infinity then crashes on import. Infinity imports
# ctranslate2 only when it is installed, and we use the default torch engine,
# so removing it changes nothing else.
FROM michaelf34/infinity:0.0.77-cpu

RUN rm -rf /app/.venv/lib/python3.10/site-packages/ctranslate2*
