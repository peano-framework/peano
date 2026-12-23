#include "tarch/memory/MemoryManager.h"

#include "tarch/Assertions.h"
#include "tarch/memory/PMRMemoryManager.h"

#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
#include "tarch/accelerator/GPUMemoryManager.h"
#endif

#include <cstdlib>

tarch::memory::MemoryManager tarch::memory::MemoryManager::_singleton;


tarch::memory::MemoryManager& tarch::memory::MemoryManager::getInstance() { return _singleton; }


tarch::memory::AbstractMemoryManager& tarch::memory::MemoryManager::getHostManager() const {
  std::call_once(_createHostManager, [this]() { _hostManager = new PMRMemoryManager(); });
  return *_hostManager;
}


tarch::memory::AbstractMemoryManager& tarch::memory::MemoryManager::getDeviceManager() const {
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  std::call_once(_createDeviceManager, [this]() { _deviceManager = new tarch::accelerator::GPUMemoryManager(); });
  return *_deviceManager;
#else
  assertionMsg(false, "code has been built without GPU offloading");
  std::abort();
#endif
}


void tarch::memory::MemoryManager::resetMemoryManager(AbstractMemoryManager* manager, DeviceType device) {
  if (isHost(device)) {
	assertion(manager != nullptr);
	assertion(manager != _hostManager);
	assertion1(_hostManager->getUsedMemory() == 0, _hostManager->toString());
	
	delete _hostManager;
	_hostManager = manager;
  } else {
	assertion(manager != nullptr);
	assertion(manager != _deviceManager);
	assertion1(_deviceManager->getUsedMemory() == 0, _deviceManager->toString());

    delete _deviceManager;
    _deviceManager = manager;
  }
}


void* tarch::memory::MemoryManager::allocateRawData(std::size_t size, AllocationMode mode) {
  return getHostManager().allocateRawData(size, mode);
}


void* tarch::memory::MemoryManager::allocateRawData(std::size_t size, DeviceType device, AllocationMode mode) {
  if (isHost(device)) {
    return allocateRawData(size, mode);
  }
  return getDeviceManager().allocateRawData(size, device, mode);
}


void tarch::memory::MemoryManager::free(void* pointer, AllocationMode mode) {
  getHostManager().free(pointer, mode);
}


void tarch::memory::MemoryManager::free(void* pointer, DeviceType device, AllocationMode mode) {
  if (isHost(device)) {
    free(pointer, mode);
  } else {
    getDeviceManager().free(pointer, device, mode);
  }
}


void tarch::memory::MemoryManager::clear() {
  getHostManager().clear();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  getDeviceManager().clear();
#endif
}


std::size_t tarch::memory::MemoryManager::getAllocatedMemory() const {
  std::size_t result = getHostManager().getAllocatedMemory();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  result += getDeviceManager().getAllocatedMemory();
#endif
  return result;
}


std::size_t tarch::memory::MemoryManager::getUsedMemory() const {
  std::size_t result = getHostManager().getUsedMemory();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  result += getDeviceManager().getUsedMemory();
#endif
  return result;
}


std::string tarch::memory::MemoryManager::toString() const {
  std::string result = "(host=" + getHostManager().toString();
#if defined(GPUOffloadingOMP) || defined(GPUOffloadingSYCL)
  result += ",devices=" + getDeviceManager().toString();
#endif
  return result + ")";
}


void tarch::memory::MemoryManager::copyData(
  void* destination, void* source, std::size_t length, DeviceType destinationDevice, DeviceType sourceDevice
) {
  if (isHost(destinationDevice) and isHost(sourceDevice)) {
    getHostManager().copyData(destination, source, length, destinationDevice, sourceDevice);
  } else {
    getDeviceManager().copyData(destination, source, length, destinationDevice, sourceDevice);
  }
}
