# This file is part of the Peano project. For conditions of distribution and
# use, please see the copyright notice at www.peano-framework.org
"""!

# Visualising and understanding the domain decomposition

In the toolbox.loadbalancing toolbox, you find a script plot-load-distribution.py which creates
plots over the data distribution.
The invocation is close to trivial

~~~~~~~~~~~~~~~~~~~~~
python3 ~/git/Peano/src/toolbox/loadbalancing/api/postprocessing/plot_load_distribution.py mpi/ccz4-backfill-fv-0.05-4-ranks.results
~~~~~~~~~~~~~~~~~~~~~

though you might want to study the help dumped if you pass --help.


The script works for shared and distributed memory and gives you a scatter plot
over the load distribution and tells you also how many trees aka subpartitions
you employ per rank.

@image html src/toolbox/loadbalancing/runtime_analysis_loadbalancing_example00.png
@image html src/toolbox/loadbalancing/runtime_analysis_loadbalancing_example01.png


## Displaying the domain decomposition in Paraview

The Peano output patch files contain the information of domain decomposition
for you to inspect. You can convert the patch files to standard vtu files using
the postprocessing script of Peano:

~~~~~~~~~~~~~~~~~~~~~~~
pvpython ~/git/Peano/python/peano4/visualisation/render.py your_output.peano-patch-file
~~~~~~~~~~~~~~~~~~~~~~~

The vtu files can be visualised via a visualisation software, and we take Paraview as the
example. In Paraview you can switch to the last variable of the grid which represents which tree
the volumes belong to:

@image html src/toolbox/loadbalancing/visualise_domain_decomposition0.png

You can further look into individual trees by adding Filters - Calculator to extract the field
information

@image html src/toolbox/loadbalancing/visualise_domain_decomposition1.png

and then apply Filters - Threshold where you can alter the minimum and maximum to visualise the
certain partition:

@image html src/toolbox/loadbalancing/visualise_domain_decomposition2.png


## Visualising Tree structure with spliting

For information of the whole structure, you need to first enable the grid plot property of
your solver:

~~~~~~~~~~~~~~~~~~~~~~~
MySolver.__init__(
  ...,
  plot_grid_properties=True
)
~~~~~~~~~~~~~~~~~~~~~~~

And launch a new simulation with only one snapshot output for your interested timestamp (to aviod
duplicate domain info from multiple snapshot, you can use parameter of ploting start time and simulation
ending time to achieve this. Obviously for static AMR the initial timesnapshot will do the work)

Then use the python script for postprocessing

~~~~~~~~~~~~~~~~~~~~~~~
pvpython ~/git/Peano/python/exahype2/postprocessing/treeReaderWithSplit.py -file-path your-grid-file-folder
~~~~~~~~~~~~~~~~~~~~~~~

it will then provide the visuilasation of the whole trees structure, with different color squres representing
nodes from different subtrees. The whole tree will be illustrated so the first matrix will always be 3^d, then
9^d, 27^d,...etc.

@image html src/toolbox/loadbalancing/visualise_tree_split.png

## Performance flaws

Inappropriate or problematic domain decomposition decisions will always
manifest in performance flaws. There are a few further resources that
discuss generic details which are not tied to this toolbox. However, they
are very useful to get the most out of this toolbox:

- Peano has a @ref page_peano_domain_decomposition "dedicated runtime analysis discussion" which
  can help to understand the runtime behaviour shaped by the domain
  decomposition.
- Peano has a dedicated page on @ref page_peano_performance_optimisation "performance optimisation".
  It discusses many flaws and how to fix them. The page below discussed more
  the rationale and provides background information why things work the way
  they do.

Further to the generic Peano discussions, individual extensions have their
own specific discussion of how to analyse and to understand performance
characteristics, which in turn again might relate to domain decomposition
decisions:

- Peano's @ref page_exahype_runtime_analysis "runtime analysis discussion" and its @ref page_exahype_performance_optimisation "performance optimisation recipes".
- ExaParty's @ref page_exaparty_performance_optimisation "performance optimisation discussion".

"""
