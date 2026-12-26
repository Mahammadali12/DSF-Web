;; Runtime support linked into each offline image. Regions above 1 GiB
;; belong to the translator. Guest pages carry read/write/execute bits.
(memory (export "memory") 17168 17168 shared)
(global $fs (export "fs") (mut i32) (i32.const 0))
(global $flags (export "flags") (mut i32) (i32.const 514))
(global $ip (export "ip") (mut i32) (i32.const 0))
(global $fault (export "fault") (mut i32) (i32.const 0))
(global $bad (export "bad") (mut i32) (i32.const 0))
(global $steps (export "steps") (mut i32) (i32.const 0))
(func $check (param $p i32) (param $n i32) (param $mode i32) (param $pc i32) (result i32)
  (local $end i32)
  local.get $p local.get $n i32.add i32.const 1 i32.sub local.set $end
  (if (i32.or (i32.ge_u (local.get $end) (i32.const 1073741824)) (i32.lt_u (local.get $end) (local.get $p)))
    (then local.get $mode global.set $fault))
  (if (i32.eqz (global.get $fault)) (then
    (if (i32.eqz (i32.and (local.get $mode) (i32.and
        (i32.load8_u offset=1124073472 (i32.shr_u (local.get $p) (i32.const 12)))
        (i32.load8_u offset=1124073472 (i32.shr_u (local.get $end) (i32.const 12))))))
      (then local.get $mode global.set $fault))))
  (if (global.get $fault) (then local.get $p global.set $bad local.get $pc global.set $ip unreachable))
  local.get $p)
;; EFLAGS: compute arithmetic status bits at original operand width.
(func $alu (param $f0 i32)(param $a i32)(param $b i32)(param $r i32)(param $bits i32)(param $kind i32)(result i32)
 (local $sign i32)(local $mask i32)(local $carry i32)(local $of i32)(local $f i32)
 i32.const 1 local.get $bits i32.const 1 i32.sub i32.shl local.set $sign
 local.get $sign i32.const 1 i32.sub local.get $sign i32.or local.set $mask
 local.get $r local.get $mask i32.and local.set $r
 local.get $f0 i32.const -2262 i32.and local.set $f
 (if (local.get $kind) (then
   local.get $a local.get $b i32.xor local.get $r i32.xor i32.const 16 i32.and local.get $f i32.or local.set $f
   (if (i32.eq (local.get $kind) (i32.const 1)) (then
     local.get $r local.get $a i32.lt_u local.set $carry
     local.get $a local.get $b i32.xor i32.const -1 i32.xor local.set $of)
    (else
     local.get $a local.get $b i32.lt_u local.set $carry
     local.get $a local.get $b i32.xor local.set $of))
   local.get $of local.get $a local.get $r i32.xor i32.and local.get $sign i32.and i32.const 0 i32.ne
   i32.const 11 i32.shl local.get $carry i32.or local.get $f i32.or local.set $f))
 local.get $f
 local.get $r i32.eqz i32.const 6 i32.shl i32.or
 local.get $r local.get $sign i32.and i32.const 0 i32.ne i32.const 7 i32.shl i32.or
 local.get $r i32.const 255 i32.and i32.popcnt i32.const 1 i32.and i32.eqz i32.const 2 i32.shl i32.or)
(func $shiftFlags (param $f0 i32)(param $a i32)(param $c i32)(param $r i32)(param $bits i32)(param $right i32)(result i32)
 (local $carry i32)(local $of i32)(local $f i32)
 (if (i32.eqz (local.get $c)) (then (return (local.get $f0))))
 local.get $f0 local.get $a i32.const 0 local.get $r local.get $bits i32.const 0 call $alu local.set $f
 local.get $a
 (select (i32.sub (local.get $c) (i32.const 1)) (i32.sub (local.get $bits) (local.get $c)) (local.get $right))
 i32.shr_u i32.const 1 i32.and local.set $carry
 local.get $r local.get $a i32.xor local.get $bits i32.const 1 i32.sub i32.shr_u i32.const 1 i32.and
 i32.const 11 i32.shl local.set $of
 local.get $f local.get $carry i32.or local.get $of i32.or)
(global $cw (export "cw") (mut i32) (i32.const 895))
(global $sw (export "sw") (mut i32) (i32.const 0))
(global $mxcsr (export "mxcsr") (mut i32) (i32.const 8064))

;; Variable per-lane packed shifts (count in the low 64 bits of xmm).
(func $vshift (param $a v128)(param $c i64)(param $op i32)(result v128)
  (if (i32.eq (local.get $op) (i32.const 0)) (then
    (if (i64.ge_u (local.get $c) (i64.const 64)) (then (return (v128.const i32x4 0 0 0 0))))
    (return (i64x2.replace_lane 1 (i64x2.replace_lane 0 (v128.const i32x4 0 0 0 0)
      (i64.shr_u (i64x2.extract_lane 0 (local.get $a)) (local.get $c)))
      (i64.shr_u (i64x2.extract_lane 1 (local.get $a)) (local.get $c))))))
  (if (i32.eq (local.get $op) (i32.const 1)) (then
    (if (i64.ge_u (local.get $c) (i64.const 64)) (then (return (v128.const i32x4 0 0 0 0))))
    (return (i64x2.replace_lane 1 (i64x2.replace_lane 0 (v128.const i32x4 0 0 0 0)
      (i64.shl (i64x2.extract_lane 0 (local.get $a)) (local.get $c)))
      (i64.shl (i64x2.extract_lane 1 (local.get $a)) (local.get $c))))))
  (local.set $c (i64.and (local.get $c) (i64.const 0xffffffff)))
  (if (i32.eq (local.get $op) (i32.const 2)) (then
    (if (i64.ge_u (local.get $c) (i64.const 32)) (then (return (v128.const i32x4 0 0 0 0))))
    (local.set $a (i32x4.shr_u (local.get $a) (i32.wrap_i64 (local.get $c))))
    (return (local.get $a))))
  (if (i32.eq (local.get $op) (i32.const 3)) (then
    (if (i64.ge_u (local.get $c) (i64.const 32)) (then (return (v128.const i32x4 0 0 0 0))))
    (return (i32x4.shl (local.get $a) (i32.wrap_i64 (local.get $c))))))
  (if (i64.ge_u (local.get $c) (i64.const 32)) (then
    (return (i32x4.shr_s (local.get $a) (i32.const 31)))))
  (i32x4.shr_s (local.get $a) (i32.wrap_i64 (local.get $c))))

;; Packed/scalar compares matching SSE predicate immediates.
(func $cmp (param $a v128)(param $b v128)(param $p i32)(param $d i32)(result v128)
  (local $eq v128)(local $lt v128)(local $le v128)(local $gt v128)(local $ne v128)(local $un v128)
  (if (local.get $d) (then
    (local.set $eq (f64x2.eq (local.get $a) (local.get $b)))
    (local.set $lt (f64x2.lt (local.get $a) (local.get $b)))
    (local.set $le (f64x2.le (local.get $a) (local.get $b)))
    (local.set $gt (f64x2.gt (local.get $a) (local.get $b)))
    (local.set $ne (f64x2.ne (local.get $a) (local.get $b)))
    (local.set $un (v128.or (f64x2.ne (local.get $a) (local.get $a)) (f64x2.ne (local.get $b) (local.get $b)))))
   (else
    (local.set $eq (f32x4.eq (local.get $a) (local.get $b)))
    (local.set $lt (f32x4.lt (local.get $a) (local.get $b)))
    (local.set $le (f32x4.le (local.get $a) (local.get $b)))
    (local.set $gt (f32x4.gt (local.get $a) (local.get $b)))
    (local.set $ne (f32x4.ne (local.get $a) (local.get $b)))
    (local.set $un (v128.or (f32x4.ne (local.get $a) (local.get $a)) (f32x4.ne (local.get $b) (local.get $b))))))
  (if (i32.eq (local.get $p) (i32.const 0)) (then (return (local.get $eq))))
  (if (i32.eq (local.get $p) (i32.const 1)) (then (return (local.get $lt))))
  (if (i32.eq (local.get $p) (i32.const 2)) (then (return (local.get $le))))
  (if (i32.eq (local.get $p) (i32.const 3)) (then (return (local.get $un))))
  (if (i32.eq (local.get $p) (i32.const 4)) (then (return (local.get $ne))))
  (if (i32.eq (local.get $p) (i32.const 5)) (then (return (v128.not (local.get $lt)))))
  (if (i32.eq (local.get $p) (i32.const 6)) (then (return (v128.not (local.get $le)))))
  (v128.not (local.get $un)))

;; CVTSS2SI and CVTSD2SI use MXCSR.RC. CVTT forms always truncate.
(func $scalarInt (param $x f64) (param $mode i32) (result i32)
  (if (i32.eqz (local.get $mode)) (then local.get $x f64.nearest local.set $x))
  (if (i32.eq (local.get $mode) (i32.const 1)) (then local.get $x f64.floor local.set $x))
  (if (i32.eq (local.get $mode) (i32.const 2)) (then local.get $x f64.ceil local.set $x))
  (if (i32.eq (local.get $mode) (i32.const 3)) (then local.get $x f64.trunc local.set $x))
  (if (i32.and (f64.lt (local.get $x) (f64.const 2147483648))
               (f64.ge (local.get $x) (f64.const -2147483648)))
    (then (return (i32.trunc_f64_s (local.get $x)))))
  global.get $mxcsr i32.const 1 i32.or global.set $mxcsr
  i32.const -2147483648)
