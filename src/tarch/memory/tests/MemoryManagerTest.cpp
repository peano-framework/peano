#include "tarch/memory/tests/MemoryManagerTest.h"

#include "tarch/accelerator/accelerator.h"
#include "tarch/memory/MemoryManager.h"
#include "tarch/memory/PMRMemoryManager.h"

using tarch::memory::AllocationMode;

tarch::memory::tests::MemoryManagerTest::MemoryManagerTest():
  TestCase("tarch::memory::MemoryManagerTest") {}

void tarch::memory::tests::MemoryManagerTest::run() {
  testMethod(testDelegationToHost);
  testMethod(testCentralAllocationRoutines);
}

void tarch::memory::tests::MemoryManagerTest::testDelegationToHost() {
  tarch::memory::AbstractMemoryManager& manager
    = tarch::memory::MemoryManager::getInstance();
  const tarch::memory::PMRMemoryManager& pool
    = tarch::memory::PMRMemoryManager::getInstance();
  const std::size_t usedBefore = pool.getUsedMemory();

  double* first = manager.allocate<double>(100);
  validate(pool.getUsedMemory() > usedBefore);
  manager.free(first);
  validateEquals(pool.getUsedMemory(), usedBefore);

#if !defined(GPUOffloadingSYCL)
  const int host   = tarch::accelerator::Device::HostDevice;
  double*   second = manager.allocate<double>(100, host);
  validate(pool.getUsedMemory() > usedBefore);
  manager.free(second, host);
  validateEquals(pool.getUsedMemory(), usedBefore);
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
