#pragma once

#include <cmath>
#include <algorithm>

#include "tarch/la/Vector.h"

namespace tutorials::exahype2::euler {

  inline void fluxGPU(
    const double* __restrict__ Q, const tarch::la::Vector<2, double>& x, int normal, double* __restrict__ F
  ) {
    const double irho = 1.0 / Q[0];
    constexpr double gamma = 1.4;
    const double p = (gamma - 1.0) * (Q[3] - 0.5 * irho * (Q[1] * Q[1] + Q[2] * Q[2]));

    switch (normal) {
      case 0:
        F[0] = Q[1];
        F[1] = irho * Q[1] * Q[1] + p;
        F[2] = irho * Q[1] * Q[2];
        F[3] = irho * Q[1] * (Q[3] + p);
        break;
      case 1:
        F[0] = Q[2];
        F[1] = irho * Q[2] * Q[1];
        F[2] = irho * Q[2] * Q[2] + p;
        F[3] = irho * Q[2] * (Q[3] + p);
        break;
    }
  }

  inline void maxEigenvalueGPU(
    const double* __restrict__ Q, const tarch::la::Vector<2, double>& x, int normal, double* __restrict__ lambdaMax
  ) {
    const double irho = 1.0 / Q[0];
    constexpr double gamma = 1.4;
    const double p = (gamma - 1.0) * (Q[3] - 0.5 * irho * (Q[1] * Q[1] + Q[2] * Q[2]));
    const double c = std::sqrt(gamma * p * irho);
    const double u = Q[1 + normal] * irho;

    lambdaMax[0] = std::max(std::abs(u + c), std::abs(u - c));
  }

}
