// This file is part of the Peano project. For conditions of distribution and
// use, please see the copyright notice at www.peano-framework.org
#pragma once

#include "tarch/memory/AbstractMemoryManager.h"

namespace tarch {
  namespace memory {
    class MemoryManager;
  }
} // namespace tarch

/**
 * Singleton that manages persistent memory in main memory and on devices
 *
 * The manager holds no memory itself. It delegates each request to
 * PMRMemoryManager (main memory) or tarch::accelerator::GPUMemoryManager
 * (devices), depending on the device. See AbstractMemoryManager for the
 * interface. Without GPU offloading, only the host is available.
 *
 * Peano codes allocate big arrays of only a few different sizes, such as the
 * data of cells and faces, at a high rate, often on one thread, and release them
 * on another one. With glibc's malloc, such a pattern
 * leaves a lot of free memory stuck within the per-thread arenas, i.e. the
 * memory footprint of a code can be way bigger than the memory it actually
 * uses.
 *
 * The manager serves Peano's data management: the data classes which the
 * Python API generates for cells and faces, the arrays of exahype2::CellData
 * and the exchange buffers of the stacks draw their memory from it. They ask
 * tarch::allocateMemory() for tarch::memory::AllocationMode::Recycle. Without
 * this flag, tarch::allocateMemory() is a plain allocation through the system,
 * i.e. compute kernels decide themselves how they handle their memory.
 *
 * Why we pool and what we have measured is recorded in the architecture
 * decision records in src/tarch/memory/adrs.
 */
class tarch::memory::MemoryManager:
  public tarch::memory::AbstractMemoryManager {
  private:
    MemoryManager() = default;

    /**
     * @return Manager of the devices. It fails if there is no GPU offloading.
     */
    static AbstractMemoryManager& getDeviceManager();

  public:
    /**
     * The instance is never destroyed. Objects with static storage duration
     * free memory while the program shuts down, and the order of these
     * destructions is not defined.
     */
    static MemoryManager& getInstance();

    void* allocateRawData(
      std::size_t size, AllocationMode mode = AllocationMode::Recycle
    ) override;

    void* allocateRawData(
      std::size_t    size,
      DeviceType     device,
      AllocationMode mode = AllocationMode::Recycle
    ) override;

    void free(
      void* pointer, AllocationMode mode = AllocationMode::Recycle
    ) override;

    void free(
      void*          pointer,
      DeviceType     device,
      AllocationMode mode = AllocationMode::Recycle
    ) override;

    /**
     * Clear the managers of the host and, with GPU offloading, of the devices.
     * Not thread-safe, see PMRMemoryManager::clear().
     */
    void clear() override;

    /**
     * @return Sum over host and devices.
     */
    std::size_t getAllocatedMemory() const override;

    /**
     * @return Sum over host and devices.
     */
    std::size_t getUsedMemory() const override;

    std::string toString() const override;
};
