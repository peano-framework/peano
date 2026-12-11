import pytest

import toolbox.loadbalancing.api.strategies.SplitTrees as split_strategy
import toolbox.loadbalancing.api.strategies.Decomposition as decomposition_strategy
from tree_builders import build_stage3_mixed_parent_case_2d


@pytest.mark.integration
def test_split_tree_flags_enable_stage3_promotion(monkeypatch):
    """
    Integration-style test for Stage III through split_tree() flags.

    We run split_tree() twice on identical input:
    - with no hierarchy optimisation: parent remains unchanged (mixed children)
    - with hierarchy optimisation: parent is promoted to dominant subtree
    """

    def _fake_stage_i(peano_tree, decomposition, **kwargs):
        # Keep preconfigured tree untouched and report synthetic Stage I stats.
        return True, [0] * len(decomposition)

    # Force split_tree() to traverse the hierarchy optimisation over our handcrafted case.
    monkeypatch.setattr(split_strategy, "distribute_leaves_along_sfc", _fake_stage_i)

    # Keep the tree numbers, which split_tree() would otherwise sort by fork order
    monkeypatch.setattr(split_strategy, "renumber_in_issue_order", lambda tree: {})

    # Baseline: no hierarchy optimisation -> mixed children should not promote parent.
    tree_stage2_only, parent_coords = build_stage3_mixed_parent_case_2d()
    decomposition_stage2_only = decomposition_strategy.equidistant_splitting(
        peano_tree=tree_stage2_only,
        number_of_subtrees=3,
    )
    split_strategy.split_tree(
        peano_tree=tree_stage2_only,
        decomposition=decomposition_stage2_only,
        enable_optimize_hierarchy=False,
    )

    assert tree_stage2_only._tree_arrays[0][parent_coords] == (1, 0)

    # Target: hierarchy optimisation -> parent promoted to dominant subtree 2.
    tree_stage2_plus_3, parent_coords = build_stage3_mixed_parent_case_2d()
    decomposition_stage2_plus_3 = decomposition_strategy.equidistant_splitting(
        peano_tree=tree_stage2_plus_3,
        number_of_subtrees=3,
    )
    split_strategy.split_tree(
        peano_tree=tree_stage2_plus_3,
        decomposition=decomposition_stage2_plus_3,
        enable_optimize_hierarchy=True,
    )

    assert tree_stage2_plus_3._tree_arrays[0][parent_coords] == (1, 2)
