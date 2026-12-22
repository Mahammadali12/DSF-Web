;; Store the physical floating point stack separately from guest addresses.
;; TOP lives in the status word. Arithmetic uses Wasm f64 precision.
(global $depth (export "depth") (mut i32) (i32.const 0))
(func $slot (param $j i32) (result i32)
  global.get $sw i32.const 11 i32.shr_u local.get $j i32.add i32.const 7 i32.and
  i32.const 3 i32.shl i32.const 2048 i32.add)
(func $top (param $delta i32)
  global.get $sw i32.const -14337 i32.and
  global.get $sw local.get $delta i32.add i32.const 14336 i32.and i32.or global.set $sw)
(func $fpFault (param $at i32)
  local.get $at global.set $ip i32.const 64 global.set $fault unreachable)
(func $st (param $j i32)(param $at i32)(result f64)
  (if (i32.ge_u (local.get $j) (global.get $depth)) (then (call $fpFault (local.get $at))))
  local.get $j call $slot f64.load)
(func $fpPush (param $v f64)(param $at i32)
  (if (i32.ge_u (global.get $depth) (i32.const 8)) (then (call $fpFault (local.get $at))))
  i32.const -2048 call $top
  global.get $depth i32.const 1 i32.add global.set $depth
  i32.const 0 call $slot local.get $v f64.store)
(func $fpPop (param $at i32)
  (if (i32.eqz (global.get $depth)) (then (call $fpFault (local.get $at))))
  i32.const 2048 call $top
  global.get $depth i32.const 1 i32.sub global.set $depth)
(func $fpSet (param $j i32)(param $v f64)(param $at i32)
  (if (i32.ge_u (local.get $j) (global.get $depth)) (then (call $fpFault (local.get $at))))
  local.get $j call $slot local.get $v f64.store)
(func $fpRound (param $v f64)(result f64)(local $mode i32)
  global.get $cw i32.const 10 i32.shr_u i32.const 3 i32.and local.set $mode
  (if (i32.eqz (local.get $mode)) (then (return (f64.nearest (local.get $v)))))
  (if (i32.eq (local.get $mode) (i32.const 1)) (then (return (f64.floor (local.get $v)))))
  (if (i32.eq (local.get $mode) (i32.const 2)) (then (return (f64.ceil (local.get $v)))))
  local.get $v f64.trunc)
(func $fpCompare (param $a f64)(param $b f64)(result i32)
  (if (f64.lt (local.get $a) (local.get $b)) (then (return (i32.const 1))))
  (if (f64.eq (local.get $a) (local.get $b)) (then (return (i32.const 64))))
  (select (i32.const 0) (i32.const 69) (f64.gt (local.get $a) (local.get $b))))
