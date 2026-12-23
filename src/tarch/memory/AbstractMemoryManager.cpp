#include "tarch/memory/AbstractMemoryManager.h"

#include <cstring>

bool tarch::memory::AbstractMemoryManager::isHost(
  [[maybe_unused]] DeviceType device
) {
  #if defined(GPUOffloadingSYCL)
  return false;
  #else
  return device == tarch::accelerator::Device::HostDevice;
  #endif
}

void tarch::memory::AbstractMemoryManager::copyData(
  void* destination, void* source, std::size_t length
) {
  std::memcpy(destination, source, length);
}
