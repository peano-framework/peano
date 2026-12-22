import exahype2.api
import exahype2.api.dslhype2 as dslhype
import os
from collections import OrderedDict
from exahype2.api import Solver, KernelFusion

def projectPatchOntoFaces2D(patchData: "double*", faceData: "double*") -> "void":
    input = DataBlock([[0, NumberOfUnknowns], [0, NV], [0, NV], [0, 1]], "patchData")

    # Copy x faces into halo
    faceLeft = DataBlock([[0, NumberOfUnknowns], [-H, H], [0, NV], [0, 1]], "&faceData[0]")
    faceRight = DataBlock([[0, NumberOfUnknowns], [-H, H], [0, NV], [0, 1]], "&faceData[2 * NV * H * NumberOfUnknowns * 2]")
    faceLeft[:, 0:H, 0:NV] = input[:, 0:H, 0:NV]
    faceRight[:, -H:0, 0:NV] = input[:, NV-H:NV, 0:NV]

    # Copy y faces into halo
    faceBottom = DataBlock([[0, NumberOfUnknowns], [0, NV], [-H, H], [0, 1]], "&faceData[1 * NV * H * NumberOfUnknowns * 2]")
    faceTop = DataBlock([[0, NumberOfUnknowns], [0, NV], [-H, H], [0, 1]], "&faceData[3 * NV * H * NumberOfUnknowns * 2]")
    faceBottom[:, 0:NV, 0:H] = input[:, 0:NV, 0:H]
    faceTop[:, 0:NV, -H:0] = input[:, 0:NV, NV-H:NV]


def projectPatchOntoFaces3D(patchData: "double*", faceData: "double*") -> "void":
    input = DataBlock([[0, NumberOfUnknowns], [0, NV], [0, NV], [0, NV], [0, 1]], "patchData")

    # Project onto x faces. Face f starts at f * NV * NV * H * NumberOfUnknowns * 2
    faceLeft = DataBlock([[0, NumberOfUnknowns], [-H, H], [0, NV], [0, NV], [0, 1]], "&faceData[0]")
    faceRight = DataBlock([[0, NumberOfUnknowns], [-H, H], [0, NV], [0, NV], [0, 1]], "&faceData[3 * NV * NV * H * NumberOfUnknowns * 2]")
    faceLeft[:, 0:H, 0:NV, 0:NV] = input[:, 0:H, 0:NV, 0:NV]
    faceRight[:, -H:0, 0:NV, 0:NV] = input[:, NV-H:NV, 0:NV, 0:NV]

    # Project onto y faces
    faceBottom = DataBlock([[0, NumberOfUnknowns], [0, NV], [-H, H], [0, NV], [0, 1]], "&faceData[1 * NV * NV * H * NumberOfUnknowns * 2]")
    faceTop = DataBlock([[0, NumberOfUnknowns], [0, NV], [-H, H], [0, NV], [0, 1]], "&faceData[4 * NV * NV * H * NumberOfUnknowns * 2]")
    faceBottom[:, 0:NV, 0:H, 0:NV] = input[:, 0:NV, 0:H, 0:NV]
    faceTop[:, 0:NV, -H:0, 0:NV] = input[:, 0:NV, NV-H:NV, 0:NV]

    # Project onto z faces
    faceFront = DataBlock([[0, NumberOfUnknowns], [0, NV], [0, NV], [-H, H], [0, 1]], "&faceData[2 * NV * NV * H * NumberOfUnknowns * 2]")
    faceBack = DataBlock([[0, NumberOfUnknowns], [0, NV], [0, NV], [-H, H], [0, 1]], "&faceData[5 * NV * NV * H * NumberOfUnknowns * 2]")
    faceFront[:, 0:NV, 0:NV, 0:H] = input[:, 0:NV, 0:NV, 0:H]
    faceBack[:, 0:NV, 0:NV, -H:0] = input[:, 0:NV, 0:NV, NV-H:NV]


class ProjectPatchOntoFacesGenerator(Solver.NumericalScheme.NumericalSchemeGenerator):
    def __init__(self, solver: Solver):
        super().__init__(solver, { KernelFusion.Off: [exahype2.api.construct_kernel_configuration_case(), exahype2.api.construct_kernel_configuration_case(target=exahype2.api.Target.Accelerator)]})
    def construct_output(self, exahype2_project, peano_project, time_step, add_global_tasks=True):
        self.__create_project_patch_functions(exahype2_project, peano_project)

    def __create_project_patch_functions(self, exahype2_project, peano4_project):
        """!
        
        Calling this function is delayed until all PDE term information is provided.
        In this way we can avoid generating code that will not be used. The following
        information is required to translate a Python function using dslhype:
        - template_parameters: the variables that are used within the Python function
            to represent external information
        - functor_parameters: the PDE terms that can be used by the solver
        - function: the Python function itself

        We never generate an MLIR version of this kernel, since it is just not worth it
        """

        dimensions = exahype2_project._dimensions
        if dimensions == 2:
            project_patch = projectPatchOntoFaces2D
        else:
            project_patch = projectPatchOntoFaces3D
        
        output_directory = peano4_project.directory
        temporary_output_directory = peano4_project.temporary_directory

        required_includes = f"""
#include "exahype2/CellData.h"
"""

        stateless_kernel_generated=False
        non_stateless_kernel_generated=False
        for (_, stateless, _, _, _) in self._configurations[KernelFusion.Off]:
            if stateless:
                stateless_kernel_generated = True
            else:
                non_stateless_kernel_generated = True
        
        temporary_kernels_directory = os.path.join(temporary_output_directory, "kernels")
        kernels_directory = "kernels"

        os.makedirs(temporary_kernels_directory, exist_ok=True)
        file = open(os.path.join(temporary_kernels_directory, f"{self._solver.name}_projectPatch{dimensions}d.h"), "w")
        file.write(f"""#pragma once
{required_includes}\n""")
        file.close()
        
        if stateless_kernel_generated:
            file = open(os.path.join(temporary_kernels_directory, f"{self._solver.name}_projectPatch{dimensions}d.cpph"), "w")
            file.write(f"""#include "{self._solver.name}_projectPatch{dimensions}d.h"\n""")
            file.close()
        
        if non_stateless_kernel_generated:
            file = open(os.path.join(temporary_kernels_directory, f"{self._solver.name}_projectPatch{dimensions}d.cpp"), "w")
            file.write(f"""#include "{self._solver.name}_projectPatch{dimensions}d.h"\n""")
            file.close()

        external_variables = {
            dslhype.Argument(dslhype.Name("NV"), dslhype.TInteger()): self._solver.numerical_scheme.patch_size,
            dslhype.Argument(dslhype.Name("H"), dslhype.TInteger()): self._solver.numerical_scheme.overlap,
            dslhype.Argument(dslhype.Name("NumberOfUnknowns"), dslhype.TInteger()): self._solver.unknowns
        }

        function_map = {}

        for (target, stateless, output_language, memory_layout, _) in self._configurations[KernelFusion.Off]:
            dslhype.translate_dslhype_function(
                solver=self._solver,
                function = project_patch,
                function_arguments=[dslhype.Argument(dslhype.Name("patchData"), dslhype.TArray(dslhype.TFloat(), 1)),
                                    dslhype.Argument(dslhype.Name("faceData"), dslhype.TArray(dslhype.TFloat(), 2, flatten=True))],
                dimensions=dimensions,
                function_map=function_map,
                external_variables=external_variables,
                pde_terms=self._solver.pde_terms,
                output_file_name=f"{self._solver.name}_projectPatch{dimensions}d",
                target=target,
                stateless=stateless,
                memory_layout=memory_layout,
                function_name=f"{self._solver.name}_projectPatch",
                output_language=output_language,
                output_directory=temporary_output_directory,
                generate_timed_version=False
            )
        
        if stateless_kernel_generated:
            file = open(os.path.join(temporary_kernels_directory, f"{self._solver.name}_projectPatch{dimensions}d.h"), "a")
            file.write(f"""#include "{self._solver.name}_projectPatch{dimensions}d.cpph" """)
            file.close()

        peano4_project.output.makefile.add_h_file(os.path.join(kernels_directory, f"{self._solver.name}_projectPatch{dimensions}d.h"))
        if stateless_kernel_generated:
            peano4_project.output.makefile.add_h_file(os.path.join(kernels_directory, f"{self._solver.name}_projectPatch{dimensions}d.cpph"))
        if non_stateless_kernel_generated:
            peano4_project.output.makefile.add_cpp_file(os.path.join(kernels_directory, f"{self._solver.name}_projectPatch{dimensions}d.cpp"), generated=True)

        file = open(os.path.join(temporary_output_directory, "kernels", f"{self._solver.name}_projectPatch.h"), "w")
        file.write(f"""#include "{self._solver.name}_projectPatch{dimensions}d.h" """)
        file.close()