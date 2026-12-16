# This file is part of the Peano project. For conditions of distribution and
# use, please see the copyright notice at www.peano-framework.org

from .BackupPatchOverlap              import BackupPatchOverlap
from .MPI                             import get_face_merge_implementation
from .MPI                             import get_cell_merge_implementation
from .PlotPatchesInPeanoBlockFormat   import PlotPatchesInPeanoBlockFormat
from .PlotPatchesOverFacesInPeanoBlockFormat import PlotPatchesOverFacesInPeanoBlockFormat
from .DynamicAMR                      import DynamicAMR
from .ProjectPatchOntoFaces           import ProjectPatchOntoFaces
from .ReconstructPatchWithHalo        import ReconstructPatchWithHalo
from .ProjectPatchWithHaloOntoFaces   import ProjectPatchWithHaloOntoFaces
from .ReconstructPatchAndApplyFunctor import ReconstructPatchAndApplyFunctor
from .InterpolateHangingFaces         import InterpolateHangingFaces
from .RestrictHangingFaces            import RestrictHangingFaces
from . import ClearFaceProjections
from .InterpolateAndRestrictCells     import InterpolateAndRestrictCells

from .ApplyPointWiselyToPatch      import ApplyPointWiselyToPatch


def __getattr__(name):
    if name == "ReconstructPatchWithHaloGenerator":
        from .ReconstructPatchWithHaloKernels import ReconstructPatchWithHaloGenerator

        return ReconstructPatchWithHaloGenerator
    if name == "ProjectPatchOntoFacesGenerator":
        from .ProjectPatchOntoFacesKernels import ProjectPatchOntoFacesGenerator

        return ProjectPatchOntoFacesGenerator
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")