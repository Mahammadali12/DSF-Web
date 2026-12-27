#pragma once
#include "scope.h"
typedef struct {
    Scope root;
    U jump,ptd,record,context,selected,selected_level,active,phase;
    int (*fixture)(Thread*);
} Exceptions;
void bind_exceptions(Thread*,Exceptions*,U);
void bind_imports(void);
