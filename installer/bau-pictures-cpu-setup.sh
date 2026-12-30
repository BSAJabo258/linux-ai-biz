#!/usr/bin/env bash
# Pictures without an NVIDIA card (docs/PICTURES.md, src/bau/media/sdcpp.py): the processor
# draws with stable-diffusion.cpp, which starts for each picture and exits after it, so the
# chat model keeps its memory (the owner, 2026-12-03: "the AI model should smart switch on and
# off"). Nothing listens on any port. Run once, as root, on the installed laptop:
#   sudo bash bau-pictures-cpu-setup.sh
# BAU_PICTURES_MODEL=/path/to/sd_xl_base_1.0.safetensors uses a copy you already have; it is
# checked either way.
# Facts, read 2026-12-03:
#   stable-diffusion.cpp (MIT) at the commit below; only its ggml, libwebp and libwebm parts are
#   needed to build sd-cli (a clean clone with just those configured on 2026-12-03).
#   SDXL base 1.0 (CreativeML Open RAIL++-M), the same file and SHA-256 as the desktop's
#   (bau-pictures-setup.sh), converted here to 8-bit GGUF by sd-cli itself; on this laptop the
#   conversion gave the SHA-256 pinned below.
#   ByteDance/SDXL-Lightning (CreativeML Open RAIL++-M on its Hugging Face page) 4-step LoRA and
#   madebyollin/taesdxl (MIT), each at a pinned revision and SHA-256.
#   The age check (same model and files as the desktop) runs in its own Python with PyTorch's
#   processor build (download.pytorch.org/whl/cpu); the versions below ran it on 2026-12-03.
set -euo pipefail

SD_COMMIT="5fdf590e4aa44598bdaeec3fbfa956aaed98b609"
HOME_DIR=/usr/local/bau-pictures-cpu
MODEL_FILE="sd_xl_base_1.0.safetensors"
MODEL_SHA256="31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b"
MODEL_URL="https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/${MODEL_FILE}"
GGUF_SHA256="7f2b746c276caf03d675bf69ee03c608425a0e8005ec61e47bba693169bf15d2"
LORA_URL="https://huggingface.co/ByteDance/SDXL-Lightning/resolve/c9a24f48e1c025556787b0c58dd67a091ece2e44/sdxl_lightning_4step_lora.safetensors"
LORA_SHA256="bf56cf2657efb15e465d81402ed481d1e11c4677e4bcce1bc11fe71ad8506b79"
TAESD_URL="https://huggingface.co/madebyollin/taesdxl/resolve/b20258aaef75ef61e659c1e0f14f251cf0ad153e/diffusion_pytorch_model.safetensors"
TAESD_SHA256="ff4824aca94dd6111e0340fa749347fb74101060d9712cb5ef1ca8f1cf17502f"
AGE_REVISION="4e02ab8057ea7fd74b1670940995c5dfda3e6ec0"
AGE_FILES=(
  "model.safetensors 1265d8e5a8a363a615898be873c224aebc6f310654bf23b1745da0975a7b7555"
  "config.json 1ce878a77395b4a6a4da291a09b2b627d7d9b31bbe3be1fb1a37ad4d63f1a7e2"
  "preprocessor_config.json 445c77049d082004aa07593344d5e1f521f1198228bf586196f70ce7ae021414"
)
TORCH="torch==2.15.0"
PY_PARTS=("transformers==5.25.1" "pillow==13.0.0")

say() { printf '%s\n' "$*"; }
# get URL DEST SHA256: download beside DEST, keep it only if it is the pinned file.
get() {
  [[ -f $2 ]] && return 0
  curl -fL --retry 5 --retry-all-errors -C - -o "$2.part" "$1"
  echo "$3  $2.part" | sha256sum -c --quiet \
    || { rm -f "$2.part"; say "${2##*/} is not the pinned file: stopping"; exit 1; }
  mv "$2.part" "$2"
}

if [[ $(id -u) -ne 0 ]]; then
  say "Run it with sudo: sudo bash $0"; exit 1
fi
if [[ -d /run/live/medium ]]; then
  say "This is the live stick: an install here is gone at restart. Install BAU to a disk first."
  exit 1
fi
# Under 16 GB the build and the 6.9 GB model's conversion froze the owner's 8 GB laptop
# (2026-12-19, seven tries); a "16 GB" machine reports a little under 15 GiB free of the kernel.
if (( $(awk '/^MemTotal:/ {print $2}' /proc/meminfo) < 15 * 1024 * 1024 )); then
  say "This computer has under 16 GB of memory: building and converting here freezes it."
  say "Draw pictures on a rented graphics card instead (docs/PICTURES.md, \"A rented graphics card\")."
  exit 1
fi
if (( $(df --output=avail -k / | tail -1) < 20 * 1024 * 1024 )); then
  say "Needs 20 GB free on / (the model is converted there once)."; exit 1
fi

say "1/5 Packages (Debian): git, cmake, the compiler, Python's venv..."
apt-get install -y git cmake g++ python3-venv curl >/dev/null
install -d -m 0755 "${HOME_DIR}" "${HOME_DIR}/bin" "${HOME_DIR}/models" \
  "${HOME_DIR}/models/lora" "${HOME_DIR}/age-model"
WORK=$(mktemp -d /var/tmp/bau-sdcpp.XXXXXX)
trap 'rm -rf "${WORK}"' EXIT

if [[ ! -x ${HOME_DIR}/bin/sd-cli ]]; then
  say "2/5 Building stable-diffusion.cpp ${SD_COMMIT:0:9} (about 15 minutes)..."
  git clone --quiet https://github.com/leejet/stable-diffusion.cpp "${WORK}/src"
  git -C "${WORK}/src" checkout --quiet "${SD_COMMIT}"
  [[ $(git -C "${WORK}/src" rev-parse HEAD) == "${SD_COMMIT}" ]] \
    || { say "stable-diffusion.cpp is not the pinned version: stopping"; exit 1; }
  git -C "${WORK}/src" submodule update --quiet --init --depth 1 \
    ggml thirdparty/libwebp thirdparty/libwebm
  cmake -S "${WORK}/src" -B "${WORK}/build" -DCMAKE_BUILD_TYPE=Release >/dev/null
  cmake --build "${WORK}/build" --target sd-cli -j "$(nproc)" >/dev/null
  install -m 0755 "${WORK}/build/bin/sd-cli" "${HOME_DIR}/bin/sd-cli"
else
  say "2/5 stable-diffusion.cpp is already built."
fi

GGUF="${HOME_DIR}/models/sdxl_base_q8_0.gguf"
if [[ ! -f ${GGUF} ]]; then
  say "3/5 The picture model (6.9 GB, checked), converted to 8 bits (4.2 GB)..."
  SRC_MODEL="${WORK}/${MODEL_FILE}"
  if [[ -n ${BAU_PICTURES_MODEL:-} ]]; then
    SRC_MODEL=${BAU_PICTURES_MODEL}
  elif [[ -f /usr/local/comfyui/ComfyUI/models/checkpoints/${MODEL_FILE} ]]; then
    SRC_MODEL=/usr/local/comfyui/ComfyUI/models/checkpoints/${MODEL_FILE}
  else
    curl -fL --retry 5 --retry-all-errors -C - -o "${SRC_MODEL}" "${MODEL_URL}"
  fi
  echo "${MODEL_SHA256}  ${SRC_MODEL}" | sha256sum -c --quiet \
    || { say "The model file is not the pinned one: stopping"; exit 1; }
  "${HOME_DIR}/bin/sd-cli" -M convert -m "${SRC_MODEL}" --type q8_0 -o "${GGUF}.part" >/dev/null
  echo "${GGUF_SHA256}  ${GGUF}.part" | sha256sum -c --quiet \
    || { rm -f "${GGUF}.part"; say "The converted model is not the checked one: stopping"; exit 1; }
  mv "${GGUF}.part" "${GGUF}"
else
  say "3/5 The picture model is already converted."
fi

say "4/5 The 4-step speed-up and the small decoder (checked)..."
get "${LORA_URL}" "${HOME_DIR}/models/lora/sdxl_lightning_4step_lora.safetensors" "${LORA_SHA256}"
get "${TAESD_URL}" "${HOME_DIR}/models/taesdxl.safetensors" "${TAESD_SHA256}"

say "5/5 The age check: its model (343 MB, checked) and its own Python (about 1 GB)..."
for entry in "${AGE_FILES[@]}"; do
  read -r f sum <<< "${entry}"
  get "https://huggingface.co/dima806/fairface_age_image_detection/resolve/${AGE_REVISION}/${f}" \
    "${HOME_DIR}/age-model/${f}" "${sum}"
done
if [[ ! -x ${HOME_DIR}/venv/bin/python ]]; then
  python3 -m venv "${HOME_DIR}/venv"
  "${HOME_DIR}/venv/bin/pip" install --quiet --index-url https://download.pytorch.org/whl/cpu "${TORCH}"
  "${HOME_DIR}/venv/bin/pip" install --quiet "${PY_PARTS[@]}"
fi
chmod -R a+rX "${HOME_DIR}"

if "${HOME_DIR}/venv/bin/python" -I -c 'import torch, transformers, PIL' 2>/dev/null; then
  say "Pictures on the processor are ready: about 6 minutes a picture, one at a time."
else
  say "Installed, but the age check's Python did not load: pictures will not be kept."
  exit 1
fi
