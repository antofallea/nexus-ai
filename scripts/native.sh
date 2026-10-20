#!/bin/sh
set -eu
mkdir -p build
rustc --edition 2021 --test native/select.rs -o build/select-tests
build/select-tests
rustc --edition 2021 -O --crate-type cdylib native/select.rs -o build/libselect.so
