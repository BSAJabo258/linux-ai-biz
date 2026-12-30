# The coach's on-device model: llama.cpp (MIT) built for the tablet's processor and wrapped by
# coach.cpp. llama.cpp is fetched by android/coach/fetch-llama.sh at the pinned release into
# ./llama.cpp (not kept in this repository).
cmake_minimum_required(VERSION 3.22)
project(coach C CXX)

set(CMAKE_CXX_STANDARD 17)
set(LLAMA_DIR ${CMAKE_CURRENT_LIST_DIR}/llama.cpp)
if(NOT EXISTS ${LLAMA_DIR}/CMakeLists.txt)
    message(FATAL_ERROR "llama.cpp missing: run bash android/coach/fetch-llama.sh first")
endif()

# CPU only, static, no extras: what one Android app needs.
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
foreach(opt LLAMA_BUILD_COMMON LLAMA_BUILD_TESTS LLAMA_BUILD_TOOLS LLAMA_BUILD_EXAMPLES
            LLAMA_BUILD_SERVER LLAMA_BUILD_APP LLAMA_OPENSSL GGML_NATIVE GGML_OPENMP
            GGML_LLAMAFILE GGML_BACKEND_DL)
    set(${opt} OFF CACHE BOOL "" FORCE)
endforeach()
# The owner's tablet (MediaTek MT8755: Cortex-A76 + A55, /proc/cpuinfo 2026-12-23 lists asimddp
# and fphp, no i8mm or SVE): dot product and half floats, nothing newer.
set(GGML_CPU_ARM_ARCH "armv8.2-a+dotprod+fp16" CACHE STRING "" FORCE)

add_subdirectory(${LLAMA_DIR} build-llama)

add_library(coach SHARED coach.cpp)
target_link_libraries(coach llama android log)
