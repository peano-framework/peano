import sys, os

sys.path.insert(0, os.path.abspath("../../src"))

import peano4.api
import exahype2
import exahype2.api.dslhype.SyntaxTree as SyntaxTree
SyntaxTree.Node.use_stdpar = True

project = exahype2.api.Project(
    namespace    = ["tutorials", "exahype2", "euler"],
    project_name = "Euler",
    directory    = "10_euler_stdpar",
    executable   = "euler",
)

solver = exahype2.api.Solver(
    "EulerFV",
    4,   # unknowns
)

solver.add_pde_term(exahype2.api.Flux(stateless=False))
solver.add_pde_term(exahype2.api.MaxEigenvalue(stateless=False))
solver.add_pde_term(exahype2.api.InitPointWisely(stateless=False))

patch_size  = 9
volume_size = 0.005

solver.numerical_scheme  = exahype2.api.fv.RusanovWithExplicitEuler(solver, patch_size)
solver.grid_construction = exahype2.api.fv.SetupSimulationOverRegularGrid(solver, volume_size=volume_size)

solver.plotter = exahype2.api.fv.PlotAsVTKFile(
    solver,
    first_plot_time_stamp = 0.0,
    time_in_between_plots = 0.005,
)

project.add_solver(solver)

project.set_global_simulation_parameters(
    dimensions   = 2,
    offset       = [-0.1, -0.1],
    size         = [ 0.2,  0.2],
    min_end_time = 0.2,
    max_end_time = 0.2,
    periodic_BC  = [True, True, True],
)

project.set_Peano4_installation(os.path.abspath("../../"), peano4.api.output.CompileMode.RELEASE)

peano4_project = project.generate_Peano4_project(verbosity=peano4.api.LoggerVerbosity.TEXT)
peano4_project.generate()
