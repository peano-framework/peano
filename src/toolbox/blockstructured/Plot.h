// This file is part of the Peano project. For conditions of distribution and
// use, please see the copyright notice at www.peano-framework.org
#pragma once


#include "peano4/utils/Globals.h"
#include "tarch/la/Vector.h"

#include <array>


namespace toolbox {
  namespace blockstructured {
    /**
     * Plot one patch of cell data
     *
     * The data are an AoS with unknowns entries per degree of freedom, with
     * dofsPerAxis degrees of freedom along each of the Dimensions axes.
     *
     * The routines are templates, as the patch file writers (text, binary) and
     * their data writers offer different plot overloads per data type: We
     * take the concrete classes and let each call resolve against them.
     *
     * @param writer       Patch file writer, such as
     *   tarch::plotter::griddata::blockstructured::PeanoTextPatchFileWriter
     * @param dataWriter   Cell data writer of this patch file writer
     * @param cellCentre   Centre of the cell which holds the patch
     * @param cellSize     Size of this cell
     * @param patchScaling Factor by which the box of the plotted patch is
     * scaled relative to the cell, around the cell's centre
     * @param data         The patch data
     */
    template <typename T, typename Writer, typename DataWriter>
    void plotPatchCellData(
      Writer&                                      writer,
      DataWriter&                                  dataWriter,
      const tarch::la::Vector<Dimensions, double>& cellCentre,
      const tarch::la::Vector<Dimensions, double>& cellSize,
      double                                       patchScaling,
      int                                          dofsPerAxis,
      int                                          unknowns,
      T*                                           data
    );

    /**
     * Same as the other plotPatchCellData(), but plot some of the unknowns only
     *
     * @param selection Indices of the unknowns to plot, in the order in which
     *   they are written. The data writer has to expect that many unknowns.
     */
    template <typename T, std::size_t N, typename Writer, typename DataWriter>
    void plotPatchCellData(
      Writer&                                      writer,
      DataWriter&                                  dataWriter,
      const tarch::la::Vector<Dimensions, double>& cellCentre,
      const tarch::la::Vector<Dimensions, double>& cellSize,
      double                                       patchScaling,
      int                                          dofsPerAxis,
      int                                          unknowns,
      const T*                                     data,
      const std::array<int, N>&                    selection
    );

    /**
     * Counterpart of plotPatchCellData() which writes vertex data
     */
    template <typename T, typename Writer, typename DataWriter>
    void plotPatchVertexData(
      Writer&                                      writer,
      DataWriter&                                  dataWriter,
      const tarch::la::Vector<Dimensions, double>& cellCentre,
      const tarch::la::Vector<Dimensions, double>& cellSize,
      double                                       patchScaling,
      int                                          dofsPerAxis,
      int                                          unknowns,
      T*                                           data
    );

    /**
     * Counterpart of plotPatchCellData() with a selection of unknowns which
     * writes vertex data
     */
    template <typename T, std::size_t N, typename Writer, typename DataWriter>
    void plotPatchVertexData(
      Writer&                                      writer,
      DataWriter&                                  dataWriter,
      const tarch::la::Vector<Dimensions, double>& cellCentre,
      const tarch::la::Vector<Dimensions, double>& cellSize,
      double                                       patchScaling,
      int                                          dofsPerAxis,
      int                                          unknowns,
      const T*                                     data,
      const std::array<int, N>&                    selection
    );
  } // namespace blockstructured
} // namespace toolbox


#include "Plot.cpph"
