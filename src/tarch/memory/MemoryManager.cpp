#include "tarch/memory/MemoryManager.h"

#include "tarch/Assertions.h"
#include "tarch/memory/PMRMemoryManager.h"

#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
#include "tarch/accelerator/GPUMemoryManager.h"
#endif

#include <cstdlib>

tarch::memory::MemoryManager& tarch::memory::MemoryManager::getInstance() {
  static tarch::memory::MemoryManager* singleton
    = new tarch::memory::MemoryManager();
  return *singleton;
}

tarch::memory::AbstractMemoryManager& tarch::memory::MemoryManager::
  getDeviceManager() {
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  return tarch::accelerator::GPUMemoryManager::getInstance();
#else
  assertionMsg(false, "code has been built without GPU offloading");
  std::abort();
#endif
}

void* tarch::memory::MemoryManager::allocateRawData(
  std::size_t size, AllocationMode mode
) {
  return PMRMemoryManager::getInstance().allocateRawData(size, mode);
}

void* tarch::memory::MemoryManager::allocateRawData(
  std::size_t size, DeviceType device, AllocationMode mode
) {
  if (isHost(device)) {
    return allocateRawData(size, mode);
  }
  return getDeviceManager().allocateRawData(size, device, mode);
}

void tarch::memory::MemoryManager::free(void* pointer, AllocationMode mode) {
  PMRMemoryManager::getInstance().free(pointer, mode);
}

void tarch::memory::MemoryManager::free(
  void* pointer, DeviceType device, AllocationMode mode
) {
  if (isHost(device)) {
    free(pointer, mode);
  } else {
    getDeviceManager().free(pointer, device, mode);
  }
}

void tarch::memory::MemoryManager::clear() {
  PMRMemoryManager::getInstance().clear();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  getDeviceManager().clear();
#endif
}

std::size_t tarch::memory::MemoryManager::getAllocatedMemory() const {
  std::size_t result = PMRMemoryManager::getInstance().getAllocatedMemory();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  result += getDeviceManager().getAllocatedMemory();
#endif
  return result;
}

std::size_t tarch::memory::MemoryManager::getUsedMemory() const {
  std::size_t result = PMRMemoryManager::getInstance().getUsedMemory();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  result += getDeviceManager().getUsedMemory();
#endif
  return result;
}

std::string tarch::memory::MemoryManager::toString() const {
  std::string result = "(host="
                       + PMRMemoryManager::getInstance().toString();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  result += ",devices=" + getDeviceManager().toString();
#endif
  return result + ")";
}
