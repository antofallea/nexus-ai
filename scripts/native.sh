#!/bin/sh
set -eu
mkdir -p build
rustc --edition 2021 --test native/select.rs -o build/select-tests
build/select-tests
rustc --edition 2021 -O --crate-type cdylib native/select.rs -o build/libselect.so
c++ -std=c++17 -O3 -fPIC -shared native/similarity.cpp -o build/libsim.so
if [ "${CUDA:-0}" = "1" ]; then
  nvcc -x cu -O3 -Xcompiler -fPIC --shared native/similarity.cpp -o build/libsim_cuda.so
fi
