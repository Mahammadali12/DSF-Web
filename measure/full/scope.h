#pragma once
#include "runtime.h"
// The root dispatcher lives as long as its guest thread. The small
// standalone propagation probe also uses stack-owned scopes.
struct Scope {
    Scope *outer;
    CPU saved;
    U kind, token, cleanup;
    int (*dispatch)(Thread*);
    U landing;
    struct Activation *current;
};
typedef struct Activation {
    struct Activation *parent;
    U slot,environment,continuation;
} Activation;

enum { NOT_BOUND=-1 };
