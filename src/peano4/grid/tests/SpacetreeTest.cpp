#include "SpacetreeTest.h"
#include "../Spacetree.h"
#include "../GridTraversalEvent.h"
#include "../TraversalObserver.h"

#include "peano4/utils/Globals.h"
#include "peano4/utils/Loop.h"

#include "tarch/la/Vector.h"


tarch::logging::Log peano4::grid::tests::SpacetreeTest::_log("peano4::grid::tests::SpacetreeTest");


#ifdef UseTestSpecificCompilerSettings
#pragma optimize("",off)
#endif


peano4::grid::tests::SpacetreeTest::SpacetreeTest():
  TestCase( "peano4::grid::tests::SpacetreeTest" ) {
}


void peano4::grid::tests::SpacetreeTest::testRestrictToCoarseGrid() {
  #if Dimensions==2
  tarch::la::Vector<Dimensions,int>  positionInPatch;
  tarch::la::Vector<Dimensions,int>  coarsePosition;

  positionInPatch = {0,0};
  coarsePosition  = {0,0};
  validateWithParams2( Spacetree::restrictToCoarseGrid(coarsePosition,positionInPatch), coarsePosition, positionInPatch );

  positionInPatch = {0,3};
  coarsePosition  = {0,1};
  validateWithParams2( Spacetree::restrictToCoarseGrid(coarsePosition,positionInPatch), coarsePosition, positionInPatch );

  positionInPatch = {3,3};
  coarsePosition  = {1,1};
  validateWithParams2( Spacetree::restrictToCoarseGrid(coarsePosition,positionInPatch), coarsePosition, positionInPatch );

  positionInPatch = {2,2};
  coarsePosition  = {1,1};
  validateWithParams2( Spacetree::restrictToCoarseGrid(coarsePosition,positionInPatch), coarsePosition, positionInPatch );

  positionInPatch = {2,3};
  coarsePosition  = {1,1};
  validateWithParams2( Spacetree::restrictToCoarseGrid(coarsePosition,positionInPatch), coarsePosition, positionInPatch );

  positionInPatch = {0,2};
  coarsePosition  = {1,1};
  validateWithParams2( !Spacetree::restrictToCoarseGrid(coarsePosition,positionInPatch), coarsePosition, positionInPatch );

  positionInPatch = {0,2};
  coarsePosition  = {0,0};
  validateWithParams2( Spacetree::restrictToCoarseGrid(coarsePosition,positionInPatch), coarsePosition, positionInPatch );
  #endif
}


void peano4::grid::tests::SpacetreeTest::testGetAdjacentDomainIds() {
  #if Dimensions==2
  Spacetree tree( {0.0,0.0}, {1.0,1.0} );
  tree._id = 1;

  GridVertex fineGridVertices[TwoPowerD];

  fineGridVertices[0].setState( GridVertex::State::New );
  fineGridVertices[0].setAdjacentRanks( {1,1,1,1} );
  fineGridVertices[0].setBackupOfAdjacentRanks( {0,0,0,0} );

  fineGridVertices[1].setState( GridVertex::State::Unrefined );
  fineGridVertices[1].setAdjacentRanks( {1,1,1,1} );
  fineGridVertices[1].setBackupOfAdjacentRanks( {1,1,1,1} );

  fineGridVertices[2].setState( GridVertex::State::Unrefined );
  fineGridVertices[2].setAdjacentRanks( {1,1,1,1} );
  fineGridVertices[2].setBackupOfAdjacentRanks( {1,1,1,1} );

  fineGridVertices[3].setState( GridVertex::State::Unrefined );
  fineGridVertices[3].setAdjacentRanks( {1,1,1,1} );
  fineGridVertices[3].setBackupOfAdjacentRanks( {1,1,1,1} );

/*
  vertex.toString():(state=New,      adjacentRanks=[1,1,1,1],backupOfAdjacentRanks=[0,0,0,0],hasBeenAntecessorOfRefinedVertexInPreviousTreeSweep=0,isAntecessorOfRefinedVertexInCurrentTreeSweep=0,numberOfAdjacentRefinedLocalCells=1684632135,x=[0.777778,0.444444],level=3),splittingIsConsideredLocal:1,joiningIsConsideredLocal:1 (file:peano4/grid/Spacetree.cpp,line:95)
  vertex.toString():(state=Unrefined,adjacentRanks=[1,1,1,1],backupOfAdjacentRanks=[1,1,1,1],hasBeenAntecessorOfRefinedVertexInPreviousTreeSweep=0,isAntecessorOfRefinedVertexInCurrentTreeSweep=0,numberOfAdjacentRefinedLocalCells=0,         x=[0.814815,0.444444],level=3),splittingIsConsideredLocal:1,joiningIsConsideredLocal:1 (file:peano4/grid/Spacetree.cpp,line:95)
  vertex.toString():(state=Unrefined,adjacentRanks=[1,1,1,1],backupOfAdjacentRanks=[1,1,1,1],hasBeenAntecessorOfRefinedVertexInPreviousTreeSweep=0,isAntecessorOfRefinedVertexInCurrentTreeSweep=0,numberOfAdjacentRefinedLocalCells=0,         x=[0.777778,0.481481],level=3),splittingIsConsideredLocal:1,joiningIsConsideredLocal:0 (file:peano4/grid/Spacetree.cpp,line:95)
  vertex.toString():(state=Unrefined,adjacentRanks=[1,1,1,1],backupOfAdjacentRanks=[1,1,1,1],hasBeenAntecessorOfRefinedVertexInPreviousTreeSweep=0,isAntecessorOfRefinedVertexInCurrentTreeSweep=0,numberOfAdjacentRefinedLocalCells=0,         x=[0.814815,0.481481],level=3),splittingIsConsideredLocal:1,joiningIsConsideredLocal:1 (file:peano4/grid/Spacetree.cpp,line:95)
*/

  int result = tree.getNeighbourTrees( fineGridVertices, 0, true );
  validateEquals( result, -1 );

  result = tree.getNeighbourTrees( fineGridVertices, 1, true );
  validateEquals( result, -1 );

  result = tree.getNeighbourTrees( fineGridVertices, 2, true );
  validateEquals( result, -1 );

  result = tree.getNeighbourTrees( fineGridVertices, 3, true );
  validateEquals( result, -1 );
  #endif
}


void peano4::grid::tests::SpacetreeTest::testRangesAlongCurve() {
  constexpr int    CellsPerAxis  = 9;
  constexpr int    NumberOfCells = Dimensions == 2 ? 81 : 729;
  constexpr double H             = 1.0 / CellsPerAxis;

  Spacetree tree(
    tarch::la::Vector<Dimensions, double>(0.0),
    tarch::la::Vector<Dimensions, double>(1.0)
  );
  const AutomatonState root         = tree._root;
  AutomatonState       invertedRoot = root;
  invertedRoot.setInverted(true);

  std::vector<AutomatonState> cells(NumberOfCells, root);
  for (int i = 0; i < NumberOfCells; i++) {
    int remainder = i;
    for (int d = 0; d < Dimensions; d++) {
      cells[i].setX(d, (remainder % CellsPerAxis) * H);
      cells[i].setH(d, H);
      remainder /= CellsPerAxis;
    }
    cells[i].setLevel(root.getLevel() + 2);
  }
  auto centre =
    [](const AutomatonState& cell) -> tarch::la::Vector<Dimensions, double> {
    return cell.getX() + 0.5 * cell.getH();
  };

  // The position of a cell along the curve is the number of cells before it
  std::vector<int> cellAtPosition(NumberOfCells, -1);
  for (int i = 0; i < NumberOfCells; i++) {
    int position = 0;
    for (int j = 0; j < NumberOfCells; j++) {
      const int order = Spacetree::
        compareAlongCurve(root, centre(cells[j]), centre(cells[i]), H);
      validateEquals((order == 0), (i == j));
      validateEquals(
        Spacetree::
          compareAlongCurve(invertedRoot, centre(cells[j]), centre(cells[i]), H),
        -order
      );
      if (order < 0) {
        position++;
      }
    }
    validateEquals(cellAtPosition[position], -1);
    cellAtPosition[position] = i;
  }

  for (int position = 1; position < NumberOfCells; position++) {
    const double distance = tarch::la::norm2(
      centre(cells[cellAtPosition[position]])
      - centre(cells[cellAtPosition[position - 1]])
    );
    validateNumericalEquals(distance, H);
  }

  constexpr int                             First = 5;
  constexpr int                             Last  = 13;
  const peano4::SplitInstruction::CellRange range{
    centre(cells[cellAtPosition[First]]),
    centre(cells[cellAtPosition[Last]]),
    H};
  const peano4::SplitInstruction::CellRange
    swappedRange{range.lastCell, range.firstCell, H};
  for (int position = 0; position < NumberOfCells; position++) {
    const AutomatonState& cell     = cells[cellAtPosition[position]];
    const bool            expected = position >= First and position <= Last;
    validateEquals(
      Spacetree::isCellWithinRange(root, cell, range, false),
      expected
    );
    validateEquals(
      Spacetree::isCellWithinRange(invertedRoot, cell, range, false),
      expected
    );
    validateEquals(
      Spacetree::isCellWithinRange(root, cell, swappedRange, false),
      expected
    );
    validateEquals(
      Spacetree::isCellWithinRange(invertedRoot, cell, swappedRange, false),
      expected
    );
  }

  // A cell of level 1 which holds the first cell of the range is only partially
  // within it
  AutomatonState coarseCell = root;
  for (int d = 0; d < Dimensions; d++) {
    coarseCell.setX(d, std::floor(range.firstCell(d) * 3.0) / 3.0);
    coarseCell.setH(d, 1.0 / 3.0);
  }
  coarseCell.setLevel(root.getLevel() + 1);
  validate(not Spacetree::isCellWithinRange(root, coarseCell, range, true));
  validate(Spacetree::isCellWithinRange(root, coarseCell, range, false));

  // An upper bound for the width of the range's cells does the same
  const peano4::SplitInstruction::CellRange
    boundedRange{range.firstCell, range.lastCell, 0.3};
  validate(Spacetree::isCellWithinRange(
    root,
    cells[cellAtPosition[Last]],
    boundedRange,
    false
  ));
  validate(not Spacetree::isCellWithinRange(
    root,
    cells[cellAtPosition[Last + 1]],
    boundedRange,
    false
  ));
}


void peano4::grid::tests::SpacetreeTest::run() {
  testMethod(testRangesAlongCurve);
  testMethod( testRestrictToCoarseGrid );
  testMethod( testGetAdjacentDomainIds );
}


#ifdef UseTestSpecificCompilerSettings
#pragma optimize("",on)
#endif
