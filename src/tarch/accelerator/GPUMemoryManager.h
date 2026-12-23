// This file is part of the Peano project. For conditions of distribution and
// use, please see the copyright notice at www.peano-framework.org
#ifndef GPU_MEMORY_MANAGER_H
#define GPU_MEMORY_MANAGER_H

#include "tarch/multicore/multicore.h"

#include "tarch/memory/LegacyMemoryManager.h"

namespace tarch {
  namespace accelerator {
    class GPUMemoryManager;
  }
}

/**
 * Singleton that manages persistent memory on the GPUs
 *
 * The idea is that this is basically a heap rep for the GPU and that code
 * requiring GPU memory does not allocate this memory but instead grabs it
 * from here. As it is not freed afterwards, we avoid overheads that arise
 * from frequent re-allocation.
 *
 * It seems that memory allocation on GPUs is very slow with most OMP runtimes.
 * Therefore, it is reasonable to manage the GPU memory in the user space.
 *
 * See tarch::memory::AbstractMemoryManager for the interface. This class
 * serves devices only, i.e. use the routines with a device argument. The ones
 * without are for main memory and fail. A device is a number with OpenMP and a
 * queue with SYCL. The pointers handed out are device pointers, i.e. do not
 * use them on the host (unless the code uses unified shared memory).
 *
 * The bookkeeping is the one of tarch::memory::LegacyMemoryManager, of which
 * we hold an instance which takes its pages from the device.
 */
class tarch::accelerator::GPUMemoryManager:
  public tarch::memory::AbstractMemoryManager {
  private:
    /**
     * Free lists whose pages live on the devices.
     */
    class DevicePool: public tarch::memory::LegacyMemoryManager {
      private:
        void* acquirePage(std::size_t size, DeviceKey device) override;
        void  releasePage(void* page, DeviceKey device) override;

      public:
        using tarch::memory::LegacyMemoryManager::DeviceKey;
        using tarch::memory::LegacyMemoryManager::allocateOnDevice;
        using tarch::memory::LegacyMemoryManager::freeOnDevice;

        /**
         * Invoke clear() while releasePage() is still available.
         */
        ~DevicePool() override;
    };

    DevicePool _devicePool;

    GPUMemoryManager() = default;

    /**
     * The key under which the pool books the pages of a device.
     */
    static DevicePool::DeviceKey toKey(DeviceType device);

  public:
    static GPUMemoryManager& getInstance();

    /**
     * Fails, as this class serves devices only.
     */
    void* allocateRawData(
      std::size_t                   size,
      tarch::memory::AllocationMode mode
      = tarch::memory::AllocationMode::Recycle
    ) override;

    void* allocateRawData(
      std::size_t                   size,
      DeviceType                    device,
      tarch::memory::AllocationMode mode
      = tarch::memory::AllocationMode::Recycle
    ) override;

    /**
     * Fails for anything but a nullptr, as this class serves devices only.
     */
    void free(
      void*                         pointer,
      tarch::memory::AllocationMode mode
      = tarch::memory::AllocationMode::Recycle
    ) override;

    void free(
      void*                         devicePointer,
      DeviceType                    device,
      tarch::memory::AllocationMode mode
      = tarch::memory::AllocationMode::Recycle
    ) override;

    void clear() override;

    std::size_t getAllocatedMemory() const override;

    std::size_t getUsedMemory() const override;

    std::string toString() const override;

    static void copyData(
      void*      destination,
      void*      source,
      size_t     length,
      DeviceType destinationDevice,
      DeviceType sourceDevice
    );
};

#endif
