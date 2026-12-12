// This file is part of the Peano project. For conditions of distribution and
// use, please see the copyright notice at www.peano-framework.org
#pragma once


#include "peano4/utils/Globals.h"
#include "tarch/la/Vector.h"
#include "tarch/logging/Log.h"
#include "toolbox/loadbalancing/AbstractLoadBalancing.h"

#include <initializer_list>
#include <limits>
#include <list>
#include <string>


namespace toolbox {
  namespace loadbalancing {
    namespace strategies {
      class Hardcoded;
    } // namespace strategies
  }   // namespace loadbalancing
} // namespace toolbox


/**
 * Hardcoded domain decomposition strategy
 *
 * Hardcoded load balancing is useful if you know exactly which domain
 * decomposition you want to build up, or if you have to debug a particular
 * (deterministic) setup. It also comes in handy whenever you can transform
 * your dynamic load balancing challenge into an offline problem. The load
 * balancing's Python API contains all the tools to derive good balancing
 * strategies for offline problems
 * (see @ref page_toolbox_loadbalancing_offline).
 *
 *
 * ## Enumerated splits
 *
 * The strategy holds an enumerated list of splits. The @f$ k @f$ th split
 * reads
 *
 * > Tree splittingTree hands numberOfCells fine grid cells over to a new tree
 * > on rank destinationRank, and it uses mode to select these cells.
 *
 * Each split is one instance of Split. It can name the first and last cell of
 * the new tree, too. Peano then only hands over cells between these two along
 * its space-filling curve.
 *
 * The strategy does not say when a split happens. It hands out the splits
 * in the order given, and it hands out the @f$ k @f$ th split as soon as
 *
 * 0. the mesh is stationary, i.e. no vertex is being refined or erased
 *    anywhere,
 * 1. the splitting tree exists on this rank,
 * 2. the splitting tree holds more than numberOfCells unrefined cells,
 *    i.e. it keeps at least one cell after the split, and
 * 3. Peano accepts the split, i.e. the splitting tree is not busy with
 *    another split or join.
 *
 * The first condition is there as Peano hands out only those cells that
 * exist when the split takes effect, one mesh sweep after the instruction.
 * Cells that are missing are not handed out later: a split that fires while
 * the mesh is still growing yields a nearly empty tree. Offline plans (see
 * the Python API) are computed for the final mesh, i.e. they assume that
 * all splits fire once it exists.
 *
 * If one of these conditions does not hold, the @f$ k @f$ th split and all
 * subsequent splits wait for the next mesh sweep. Several splits can go out
 * in the same mesh sweep. Cells that the splitting tree has already promised
 * to other trees in this sweep do not count towards the second condition.
 *
 * @image html Hardcoded.png
 *
 * The picture is generated from Hardcoded.dot via
 *
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * dot -Tpng -Gdpi=110 Hardcoded.dot -o Hardcoded.png
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 *
 * Each issued split counts in the statistics of the load balancing, i.e.
 * hasSplitRecently() holds after it and hasMeshBeenStationary() only once the
 * new trees have received their cells. A mesh construction which waits for
 * these predicates (the setup) therefore keeps on sweeping until the splits
 * have taken effect.
 *
 * Peano inverts its traversal in every other mesh sweep, i.e. a split which
 * goes out in an inverted sweep picks its cells from the other end of the
 * space-filling curve. The new tree still gets the requested number of cells.
 * If a split names its first and last cell, the inversion does not matter:
 * The cells are the same in either direction.
 *
 * Splits therefore fire in the first mesh sweep in which the mesh does not
 * change anymore. If an adaptive mesh keeps refining throughout the
 * simulation, no split fires until it is stationary.
 *
 *
 * ## Split modes
 *
 * peano4::SplitInstruction::Mode::AggressiveTopDown hands over whole refined
 * cells including all their children, while
 * peano4::SplitInstruction::Mode::BottomUp selects cells on the finest mesh
 * level. Peano applies the mode of the first split that a tree triggers in a
 * mesh sweep to all splits of this tree in this sweep. The strategy
 * therefore never lets one tree issue two splits with different modes in the
 * same mesh sweep. A split with a different mode waits for the next mesh
 * sweep.
 *
 *
 * ## Examples
 *
 * Split a regular mesh of @f$ 27 \times 27 @f$ cells into four trees on
 * one rank:
 *
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * using toolbox::loadbalancing::strategies::Hardcoded;
 *
 * new Hardcoded({
 *   // splitting tree, number of cells, destination rank, mode
 *   {0, 182, 0, peano4::SplitInstruction::Mode::AggressiveTopDown},
 *   {0, 182, 0, peano4::SplitInstruction::Mode::AggressiveTopDown},
 *   {0, 182, 0, peano4::SplitInstruction::Mode::AggressiveTopDown}
 * });
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 *
 * Tree 0 holds 9 and then 81 cells while the mesh is built up, which is not
 * enough for the first split. Once tree 0 holds all 729 cells, all three
 * splits go out in the same mesh sweep: Tree 0 has 729, 547 and 365 cells
 * left over, respectively, before it hands out the next 182 cells.
 *
 * If you change the mode of the last split into BottomUp
 *
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * new Hardcoded({
 *   {0, 182, 0, peano4::SplitInstruction::Mode::AggressiveTopDown},
 *   {0, 182, 0, peano4::SplitInstruction::Mode::AggressiveTopDown},
 *   {0, 182, 0, peano4::SplitInstruction::Mode::BottomUp}
 * });
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 *
 * then the first two splits go out together, while the third split is not
 * allowed to go out in the same sweep as the top-down splits. It goes out one
 * mesh sweep later. As it uses BottomUp, it hands over exactly 182 cells,
 * while the two top-down splits hand over whole refined cells and hence end
 * up with slightly more or fewer cells.
 *
 * Splits can also continue to split trees that earlier splits have created:
 *
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * new Hardcoded({
 *   {0, 364}, // creates tree 1
 *   {1, 182}  // splits tree 1
 * });
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 *
 * Here, the second split waits until tree 1 exists and holds more than 182
 * cells.
 *
 *
 * ## MPI
 *
 * All ranks receive the same configuration. Each rank keeps only the splits
 * whose splitting tree lives on this rank and hands them out in the order
 * given. Splits of trees on other ranks hence never block a rank, and the
 * ranks do not have to synchronise.
 *
 * To tell which rank hosts a tree, we rely on Peano's tree numbering, which
 * is round robin: peano4::parallel::Node::getId() gives the nth tree on rank
 * r the number n*R+r for R ranks, and peano4::parallel::Node::getRank() maps
 * tree number t onto rank t%R. A split instruction cannot say which number
 * the tree that it creates will get, as Peano picks this number. We therefore
 * always assume that the trees are assigned to the ranks round robin, i.e.
 * that the tree which the configuration calls t is created on rank t%R. Only
 * then does a later split of tree t in the configuration split the right tree.
 * The Python API (create_constructor_initialisation_string() in
 * toolbox.loadbalancing.api.output.Hardcoded) checks this assumption, as only
 * the offline plan knows which tree each split is meant to create.
 *
 * The idea behind the hardcoded strategy is that users pipe in a particular
 * configuration tied to their specific choice of ranks. If a hardcoded setup
 * does not use all ranks, there's nothing we can do here. Indeed, there might
 * be cases where this makes sense, if the hardcoded strategy is used in
 * combination with another load balancing scheme. If the strategy is used with
 * fewer ranks than the configuration uses, i.e. if the hardcoded strategy wants
 * to deploy to rank 20 and there are only 10 ranks, then we write an error and
 * continue with a mock up. See Split::validateAndAmend() for details.
 *
 *
 * ## Support for files
 *
 * I originally thought it would be nice to have support for hard-coded
 * load-balancing being encoded in a file. However, this contradicts Peano's
 * philosophy that everything should be in the Python script. Therefore, this
 * strategy does **not** support file I/O but the load balancing's Python
 * interface does.
 *
 *
 * ## Trivia
 *
 * There's also a hardcoded orchestration strategy in
 * tarch::multicore::orchestration::Hardcoded. This is a totally different
 * notion of being hardcoded: There's the decision-making is hardcoded whereas
 * here the actual decisions are. In this sense, the present name might be
 * chosen inappropriately.
 */
class toolbox::loadbalancing::strategies::Hardcoded:
  public toolbox::loadbalancing::AbstractLoadBalancing {
public:
  /**
   * Default for the maximum mesh width of a split
   *
   * A split with this value is due once the mesh is stationary, i.e. once the
   * mesh setup has finished. This is the behaviour described in the class
   * documentation. Any other value is a maximum mesh width, see the
   * constructor.
   */
  static constexpr double OnceMeshSetupFinishes = -1.0;

  /**
   * One split instruction
   *
   * The struct is an aggregate, i.e. you can initialise it with braces in the
   * order of its attributes and drop the trailing ones which shall keep their
   * default.
   */
  struct Split {
    /**
     * Value of firstCell and lastCell if the plan does not name these cells
     */
    static constexpr double UnknownCell = std::numeric_limits<
      double>::quiet_NaN();

    int splittingTree   = 0;
    int numberOfCells   = 0;
    int destinationRank = 0;

    peano4::SplitInstruction::Mode mode = peano4::SplitInstruction::Mode::
      BottomUp;

    /**
     * Maximum mesh width
     *
     * A split with a width h is due if and only if the smallest mesh width of
     * the spacetree is smaller than or equal to h. It then does not wait for
     * the mesh to become stationary. The remaining conditions of the class
     * documentation (tree exists, enough cells, split accepted) still apply.
     * The value OnceMeshSetupFinishes keeps the behaviour of waiting for a
     * stationary mesh.
     */
    double maxMeshWidth = OnceMeshSetupFinishes;

    /**
     * Centre of the first cell of the new tree
     *
     * First and last refer to the Peano space-filling curve as a non-inverted
     * traversal runs through it, among the cells which the split hands over,
     * i.e. the cells of the new tree on the level of the split at the time of
     * the split. Peano inverts its traversal every other sweep, so first and
     * last can be inverted: The cell which Peano assigns first can be
     * lastCell. peano4::SplitInstruction::CellRange therefore treats the two
     * as unordered ends.
     *
     * A number of cells alone does not say which cells the new tree gets: That
     * depends on the direction of the traversal in which the split happens to
     * fire. The two cells pin down the partition of the plan. We pass their
     * centres, as the C++ side knows nothing about the arrays of the plan.
     *
     * If both cells are set, they go into the split instruction. maxMeshWidth
     * then also says on which level the two cells are: the coarsest level
     * whose mesh width does not exceed it. Without a maxMeshWidth, the cells
     * have to be given on the finest level of the mesh.
     */
    tarch::la::Vector<Dimensions, double> firstCell{UnknownCell};

    /**
     * Centre of the last cell of the new tree, see firstCell
     */
    tarch::la::Vector<Dimensions, double> lastCell{UnknownCell};

    /**
     * Has the mesh reached the state in which this split is allowed
     *
     * Stationary mesh for OnceMeshSetupFinishes, otherwise the smallest mesh
     * width has to be at most maxMeshWidth.
     *
     * Tree 0 looks at the mesh width of the whole mesh. Any other tree, i.e.
     * the head of a chain of ADR 0003 which hands cells on to further trees,
     * looks at the mesh width of its own cells: other parts of the mesh are
     * finer long before the head has unfolded the cell it has received, and the
     * split would fire while the head holds a few coarse cells only. A tree
     * which does not exist on this rank is not ready.
     */
    bool isMeshReady() const;

    /**
     * Instruction which we hand over to Peano
     *
     * It has a range if and only if the split names both of its cells.
     */
    peano4::SplitInstruction toSplitInstruction() const;

    std::string toString() const;

    /**
     * Validate a split instruction
     *
     * This operation validates the split operation and amends its state if
     * required. That means notably that it looks if the target tree does
     * exist in an MPI environment. If not, it uses a module division to fix
     * the assignment.
     *
     *
     * ## Implementation pitfalls
     *
     * I originally called validateAndAmend immediately when I built up the
     * split lists. However, this happens at startup time for many codes. At
     * this point MPI_Init might not have been called, i.e. the rank might
     * not yet be properly configured.
     */
    void validateAndAmend();
  };

  /**
   * Construct hard-coded load balancing strategy
   *
   * Entry @f$ k @f$ of the list describes the @f$ k @f$ th split. So if you
   * pass
   *
   * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
   * {{2, 11, 22}, {2, 12, 23}, {2, 13, 24}}
   * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
   *
   * then tree 2 will split three times. It will deploy 11, 12 and 13 cells
   * to the ranks 22, 23 and 24, respectively. See the class documentation
   * for when the splits happen, and Split for the remaining attributes.
   *
   *
   * ## Implementation
   *
   * I originally wanted the constructor to dumb some info on what
   * type of load balancing exactly had been constructed. However, some codes
   * use the load balancing object as static variable, so it might come up
   * before the logging infrastructure is properly configured. This means
   * that the logInfo will crash. So better stay silent and avoid logInfo()
   * calls here.
   *
   *
   * ## Pitfall
   *
   * At this point, I may not yet call validateAndAmend() or filter out the
   * splits of other ranks, as this requires MPI to be properly initialised.
   * If the hardcoded strategy is used as kind of a global variable - a
   * typical application case - then the initialisation consequently breaks
   * down. Both steps therefore happen in the first finishStep().
   */
  Hardcoded(std::initializer_list<Split> splits);

  /**
   * Finish the current sweep
   *
   *
   * ## Issue the split instructions
   *
   * This routine hands out the splits that are due according to the rules
   * in the class documentation. Upon the first call, it also drops all
   * splits whose splitting tree is hosted by another rank, and it validates
   * the remaining ones.
   *
   * ## Disable strategy
   *
   * If all the splits have been issued, the strategy disables
   * itself. Usually, it is up to the user to disable a load balancing
   * scheme if they want this to happen. For the hard-coded variant, this
   * makes no sense: If there are no split instructions left over, we can
   * as well just disable the strategy straightaway. This helps to speed up
   * other things potentially, where a decision depends on the load balancing
   * being deactivated already.
   *
   * ## Update statistics
   *
   * Standard step of any load balancing: update the global view of the
   * statistics, and then also the blacklist. Eventually, we dump the
   * statistics to the terminal.
   */
  virtual void finishStep() override;

  virtual void finishSimulation() override;

  /**
   * Ignore requests to switch the strategy off while splits are pending
   *
   * The strategy switches itself off (finishStep()) as soon as all splits
   * have been issued, and never before. ExaHyPE's setup therefore needs no
   * special treatment of it: it keeps the load balancing on until the mesh
   * adaptation of the setup has terminated and switches it off for the time
   * stepping then, when no splits are left. Any other attempt to switch it off
   * earlier (a hand-written main, the time stepping of a code that skipped the
   * setup) is ignored, as the splits would never be handed out otherwise.
   */
  virtual void enable(bool value) override;

  /**
   * Stagnated as soon as no split has happened recently
   *
   * A split which waits for a finer mesh or for more cells is no activity:
   * the strategy then does nothing, i.e. the mesh construction which waits
   * for it terminates once the mesh is stationary. Splits that are still
   * pending wait for a later phase of the setup (the adaptivity criterion
   * refines after the initial condition) which repeats until the strategy has
   * carried them out and the mesh is stationary again. If splits are left when
   * the setup has finished, finishMeshConstruction() reports the error.
   *
   * The strategy stays enabled until the last split has been handed out.
   */
  virtual bool hasStagnated() const override;

  /**
   * Splits left over after the setup are an error
   *
   * When the setup has terminated, the mesh is what the simulation works on.
   * A split which has not been handed out then asks for more cells than the
   * mesh holds (or for a tree which does not exist), i.e. the offline plan
   * was computed for another mesh than the one the code constructs, e.g. for
   * a mesh which was refined further or for another domain, volume size or
   * patch size. The routine writes an error which names the first split and
   * terminates the code.
   */
  virtual void finishMeshConstruction() override;

private:
  static tarch::logging::Log _log;

  /**
   * Drop the splits of other ranks and validate the remaining ones
   *
   * Is called by the first finishStep(). See the pitfall discussion in the
   * constructor.
   */
  void keepAndValidateLocalSplits();

  /**
   * Hand out the splits that are due
   *
   * Runs through the splits in the order given and stops at the first split
   * which is not due yet. See the class documentation for the rules.
   */
  void issueSplits();

  std::list<Split> _splits;

  bool _hasKeptAndValidatedLocalSplits;
};
