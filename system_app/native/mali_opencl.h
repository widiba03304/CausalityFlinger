#pragma once
#include <string>
#include <functional>
#include <cstdint>
#include "ggml-backend.h"

// Mali OpenCL matrix accelerator for llama.cpp's standard ggml scheduler.
// Unsupported operators stay on the CPU; all supported matrix products use real GPU kernels.
void cf_opencl_register(std::function<bool()> cancelled);
std::string cf_opencl_probe();
std::string cf_opencl_stats();
void cf_opencl_reset_stats();

std::string cf_opencl_last_error();
uint64_t cf_opencl_matmul_count();
