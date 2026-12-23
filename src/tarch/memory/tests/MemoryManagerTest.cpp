#include "tarch/memory/tests/MemoryManagerTest.h"

#include "tarch/accelerator/accelerator.h"
#include "tarch/memory/LegacyMemoryManager.h"
#include "tarch/memory/MemoryManager.h"
#include "tarch/memory/PMRMemoryManager.h"

using tarch::memory::AllocationMode;

tarch::memory::tests::MemoryManagerTest::MemoryManagerTest():
  TestCase("tarch::memory::MemoryManagerTest") {}

void tarch::memory::tests::MemoryManagerTest::run() {
  testMethod(testDelegationToHost);
  testMethod(testCentralAllocationRoutines);
  testMethod(testResetMemoryManager);
}

void tarch::memory::tests::MemoryManagerTest::testDelegationToHost() {
  tarch::memory::AbstractMemoryManager& manager
    = tarch::memory::MemoryManager::getInstance();
  const std::size_t usedBefore = manager.getUsedMemory();

  double* first = manager.allocate<double>(100);
  validate(manager.getUsedMemory() > usedBefore);
  manager.free(first);
  validateEquals(manager.getUsedMemory(), usedBefore);

#if !defined(GPUOffloadingSYCL)
  const int host   = tarch::accelerator::Device::HostDevice;
  double*   second = manager.allocate<double>(100, host);
  validate(manager.getUsedMemory() > usedBefore);
  manager.free(second, host);
  validateEquals(manager.getUsedMemory(), usedBefore);

  double source      = 42.0;
  double destination = 0.0;
  manager.copyData(&destination, &source, sizeof(double), host, host);
  validateEquals(destination, 42.0);
#endif
}

void tarch::memory::tests::MemoryManagerTest::testCentralAllocationRoutines() {
  tarch::memory::MemoryManager& pool = tarch::memory::MemoryManager::getInstance();
  const std::size_t usedBefore       = pool.getUsedMemory();

  // Without a mode, the pool is not involved
  double* plain = tarch::allocateMemory<double>(
    123, tarch::MemoryLocation::Heap
  );
  validateEquals(pool.getUsedMemory(), usedBefore);
  tarch::freeMemory(plain, tarch::MemoryLocation::Heap);

  double* pooled = tarch::allocateMemory<double>(
    123,
    tarch::MemoryLocation::Heap,
    tarch::accelerator::Device::HostDevice,
    AllocationMode::Recycle
  );
  validate(pool.getUsedMemory() > usedBefore);
  tarch::freeMemory(
    pooled,
    tarch::MemoryLocation::Heap,
    tarch::accelerator::Device::HostDevice,
    AllocationMode::Recycle
  );
  validateEquals(pool.getUsedMemory(), usedBefore);
}

void tarch::memory::tests::MemoryManagerTest::testResetMemoryManager() {
#if !defined(GPUOffloadingSYCL)
  tarch::memory::MemoryManager& dispatcher = tarch::memory::MemoryManager::getInstance();

  tarch::memory::LegacyMemoryManager* legacy = new tarch::memory::LegacyMemoryManager();
  dispatcher.resetMemoryManager(legacy, tarch::accelerator::Device::HostDevice);

  double* data = dispatcher.allocate<double>(100);
  validate(legacy->getUsedMemory() > 0);
  dispatcher.free(data);
  validateEquals(legacy->getUsedMemory(), 0);

  // Restore the default, which deletes legacy
  dispatcher.resetMemoryManager(new tarch::memory::PMRMemoryManager(), tarch::accelerator::Device::HostDevice);
#endif
}
