from check import check,b,d
if d.name.endswith('-counts'):
    check('fast','browser')
    b.browser('fast','counts',False,120)
elif d.name.endswith('-profile'):
    b.browser('fast','snapshot',False,120,snapshot=True)
else:raise ValueError(d)
