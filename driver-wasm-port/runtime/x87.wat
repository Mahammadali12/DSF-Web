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

;; Transcendental helpers. Extended precision is represented as f64.
(func $f2xm1 (param $x f64)(result f64)(local $t f64)(local $p f64)
  local.get $x f64.const 0.6931471805599453 f64.mul local.set $t
  f64.const 4.779477332387385e-14 local.set $p
  local.get $p local.get $t f64.mul f64.const 7.647163731819816e-13 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 1.1470745597729725e-11 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 1.6059043836821613e-10 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 2.08767569878681e-09 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 2.505210838544172e-08 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 2.755731922398589e-07 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 2.7557319223985893e-06 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 2.48015873015873e-05 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 0.0001984126984126984 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 0.001388888888888889 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 0.008333333333333333 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 0.041666666666666664 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 0.16666666666666666 f64.add local.set $p
  local.get $p local.get $t f64.mul f64.const 0.5 f64.add local.set $p
  local.get $t local.get $t local.get $t f64.mul local.get $p f64.mul f64.add)
(func $log2 (param $x f64)(result f64)
 (local $bits i64)(local $e i32)(local $m f64)(local $z f64)(local $z2 f64)(local $p f64)
 ;; NaN and negative
 (if (i32.or (f64.ne (local.get $x) (local.get $x)) (f64.lt (local.get $x) (f64.const 0)))
   (then (return (f64.div (f64.const 0) (f64.const 0)))))
 (if (f64.eq (local.get $x) (f64.const 0)) (then (return (f64.const -inf))))
 (if (f64.eq (local.get $x) (f64.const inf)) (then (return (f64.const inf))))
 local.get $x i64.reinterpret_f64 local.set $bits
 local.get $bits i64.const 0x7ff0000000000000 i64.and i64.eqz
 (if (then
   local.get $x f64.const 4503599627370496 f64.mul i64.reinterpret_f64 local.set $bits
   i32.const -52 local.set $e)
  (else i32.const 0 local.set $e))
 local.get $bits i64.const 52 i64.shr_u i64.const 2047 i64.and i32.wrap_i64 i32.const 1023 i32.sub
 local.get $e i32.add local.set $e
 local.get $bits i64.const 0x000fffffffffffff i64.and i64.const 0x3ff0000000000000 i64.or
 f64.reinterpret_i64 local.set $m
 ;; Reduce to [sqrt(1/2), sqrt(2)]
 (if (f64.gt (local.get $m) (f64.const 1.4142135623730951))
   (then (local.set $m (f64.mul (local.get $m) (f64.const 0.5)))
         (local.set $e (i32.add (local.get $e) (i32.const 1)))))
 local.get $m f64.const 1 f64.sub local.get $m f64.const 1 f64.add f64.div local.set $z
 local.get $z local.get $z f64.mul local.set $z2
 ;; 2*z*(1 + z2/3 + z2^2/5 + ... + z2^10/21)
 f64.const 0.058823529411764705 local.set $p
  ;; atanh series
  local.get $p local.get $z2 f64.mul f64.const 0.05263157894736842 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.058823529411764705 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.06666666666666667 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.07692307692307693 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.09090909090909091 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.1111111111111111 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.14285714285714285 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.2 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 0.3333333333333333 f64.add local.set $p
  local.get $p local.get $z2 f64.mul f64.const 1.0 f64.add local.set $p
  local.get $z local.get $p f64.mul f64.const 2 f64.mul
  f64.const 0.6931471805599453 f64.div
  local.get $e f64.convert_i32_s f64.add)
(func $pow2 (param $n f64)(result f64)(local $i i32)
  local.get $n f64.trunc local.set $n
  (if (f64.ne (local.get $n) (local.get $n)) (then (return (local.get $n))))
  (if (f64.ge (local.get $n) (f64.const 1024)) (then (return (f64.const inf))))
  (if (f64.le (local.get $n) (f64.const -1075)) (then (return (f64.const 0))))
  local.get $n i32.trunc_f64_s local.set $i
  (if (i32.le_s (local.get $i) (i32.const 1023)) (then
    (if (i32.ge_s (local.get $i) (i32.const -1022)) (then
      (return (f64.reinterpret_i64 (i64.shl (i64.extend_i32_s (i32.add (local.get $i) (i32.const 1023))) (i64.const 52))))))))
  (if (i32.lt_s (local.get $i) (i32.const -1074)) (then (return (f64.const 0))))
  (f64.reinterpret_i64 (i64.shl (i64.const 1) (i64.extend_i32_s (i32.add (local.get $i) (i32.const 1074))))))
;; shortcut: complete reduction in f64, quotient bits kept for CRT fmod loop; model partial 80-bit reduction if needed
(func $fprem (param $x f64)(param $y f64)(result f64)
  (local $q f64)(local $qi i32)
  local.get $x local.get $y f64.div f64.trunc local.set $q
  global.get $sw i32.const -18177 i32.and global.set $sw
  (if (f64.eq (f64.sub (local.get $q) (local.get $q)) (f64.const 0))
    (then
      (local.set $qi (i32.trunc_sat_f64_s (local.get $q)))
      (global.set $sw (i32.or (global.get $sw)
        (i32.or (i32.shl (i32.and (local.get $qi) (i32.const 4)) (i32.const 6))
                (i32.or (i32.shl (i32.and (local.get $qi) (i32.const 1)) (i32.const 9))
                        (i32.shl (i32.and (local.get $qi) (i32.const 2)) (i32.const 13))))))))
  (f64.sub (local.get $x) (f64.mul (local.get $q) (local.get $y))))
(func $ld80 (param $bits i64)(param $hi i32)(result f64)
  (local $e i32)(local $m i64)(local $r i64)(local $sign i64)
  (local.set $e (i32.and (local.get $hi) (i32.const 0x7fff)))
  (local.set $sign (i64.shl (i64.extend_i32_u (i32.and (local.get $hi) (i32.const 0x8000))) (i64.const 48)))
  (if (i32.eqz (local.get $e)) (then (return (f64.reinterpret_i64 (local.get $sign)))))
  (if (i32.eq (local.get $e) (i32.const 0x7fff)) (then
    (if (i64.eqz (i64.and (local.get $bits) (i64.const 0x7fffffffffffffff))) (then
      (return (f64.reinterpret_i64 (i64.or (local.get $sign) (i64.const 0x7ff0000000000000))))))
    (return (f64.const nan))))
  local.get $bits i64.const 11 i64.shr_u local.set $m
  (if (i64.ne (i64.and (local.get $bits) (i64.const 0x400)) (i64.const 0))
    (then (local.set $m (i64.add (local.get $m) (i64.const 1)))))
  (if (i64.ge_u (local.get $m) (i64.const 0x0020000000000000)) (then
    (local.set $m (i64.shr_u (local.get $m) (i64.const 1)))
    (local.set $e (i32.add (local.get $e) (i32.const 1)))))
  (local.set $r (i64.and (local.get $m) (i64.const 0x000fffffffffffff)))
  (local.set $e (i32.sub (local.get $e) (i32.const 15360)))
  (if (i32.le_s (local.get $e) (i32.const 0)) (then
    (if (i32.le_s (local.get $e) (i32.const -52)) (then (return (f64.reinterpret_i64 (local.get $sign)))))
    (local.set $r (i64.shr_u (i64.or (local.get $r) (i64.const 0x0010000000000000))
      (i64.extend_i32_s (i32.sub (i32.const 1) (local.get $e)))))
    (return (f64.reinterpret_i64 (i64.or (local.get $r) (local.get $sign))))))
  (if (i32.gt_s (local.get $e) (i32.const 2046)) (then
    (return (f64.reinterpret_i64 (i64.or (local.get $sign) (i64.const 0x7ff0000000000000))))))
  (f64.reinterpret_i64 (i64.or (i64.or (local.get $r)
    (i64.shl (i64.extend_i32_u (local.get $e)) (i64.const 52))) (local.get $sign))))

;; Save/restore the modeled x87 state. Physical slots keep 8-byte f64 values
;; inside the 10-byte register fields, plus depth in the tag-word slot.
(func $fpSave (param $p i32)(param $reset i32)(local $j i32)
  (i32.store (local.get $p) (global.get $cw))
  (i32.store offset=4 (local.get $p) (global.get $sw))
  (i32.store offset=8 (local.get $p) (global.get $depth))
  (if (i32.eqz (local.get $reset)) (then (global.set $cw (i32.or (global.get $cw) (i32.const 63))) return))
  (local.set $j (i32.const 0))
  (loop $l
    (i64.store (i32.add (local.get $p) (i32.add (i32.const 28) (i32.mul (local.get $j) (i32.const 10))))
      (i64.load (i32.add (i32.const 2048) (i32.shl (local.get $j) (i32.const 3)))))
    (local.set $j (i32.add (local.get $j) (i32.const 1)))
    (br_if $l (i32.lt_u (local.get $j) (i32.const 8))))
  (if (local.get $reset) (then
    (global.set $cw (i32.const 0x37f))
    (global.set $sw (i32.const 0))
    (global.set $depth (i32.const 0)))))
(func $fpRestore (param $p i32)(local $j i32)
  (global.set $cw (i32.load (local.get $p)))
  (global.set $sw (i32.load offset=4 (local.get $p)))
  (global.set $depth (i32.load offset=8 (local.get $p)))
  (local.set $j (i32.const 0))
  (loop $l
    (i64.store (i32.add (i32.const 2048) (i32.shl (local.get $j) (i32.const 3)))
      (i64.load (i32.add (local.get $p) (i32.add (i32.const 28) (i32.mul (local.get $j) (i32.const 10))))))
    (local.set $j (i32.add (local.get $j) (i32.const 1)))
    (br_if $l (i32.lt_u (local.get $j) (i32.const 8)))))
(func $fpEnvLoad (param $p i32)
  (global.set $cw (i32.load (local.get $p)))
  (global.set $sw (i32.load offset=4 (local.get $p)))
  (global.set $depth (i32.load offset=8 (local.get $p))))

;; Classify the stored binary64 approximation of ST(0) in C3,C2,C0.
;; C1 carries the sign, including negative zero.
(func $fxam (local $bits i64) (local $exp i32) (local $frac i32) (local $class i32)
  i32.const 0 call $slot i64.load local.tee $bits
  i64.const 52 i64.shr_u i32.wrap_i64 i32.const 2047 i32.and local.set $exp
  local.get $bits i64.const 12 i64.shl i64.eqz i32.eqz local.set $frac
  i32.const 1024 local.set $class
  (if (i32.eqz (local.get $exp)) (then
    (local.set $class (select (i32.const 17408) (i32.const 16384) (local.get $frac)))))
  (if (i32.eq (local.get $exp) (i32.const 2047)) (then
    (local.set $class (select (i32.const 256) (i32.const 1280) (local.get $frac)))))
  (if (i32.eqz (global.get $depth)) (then i32.const 16640 local.set $class))
  global.get $sw i32.const -18177 i32.and local.get $class i32.or
  local.get $bits i64.const 54 i64.shr_u i32.wrap_i64 i32.const 512 i32.and i32.or global.set $sw)

;; Widen the internal binary64 value to an explicit 64-bit significand
;; and a signed 15-bit exponent field. This cannot restore lost precision.
(func $store80 (param $p i32)(param $x f64)
  (local $raw i64)(local $e i32)(local $mantissa i64)(local $shift i64)
  local.get $x i64.reinterpret_f64 local.tee $raw
  i64.const 52 i64.shr_u i32.wrap_i64 i32.const 2047 i32.and local.set $e
  local.get $raw i64.const 12 i64.shl i64.const 1 i64.shr_u local.set $mantissa
  (if (local.get $e)
    (then
      (local.set $e (select (i32.const 32767) (i32.add (local.get $e) (i32.const 15360))
        (i32.eq (local.get $e) (i32.const 2047))))
      local.get $mantissa i64.const 0x8000000000000000 i64.or local.set $mantissa)
    (else
      (if (i64.ne (local.get $mantissa) (i64.const 0)) (then
        local.get $mantissa i64.clz local.set $shift
        local.get $mantissa local.get $shift i64.shl local.set $mantissa
        i32.const 15361 local.get $shift i32.wrap_i64 i32.sub local.set $e))))
  local.get $p local.get $mantissa i64.store
  local.get $p local.get $raw i64.const 48 i64.shr_u i32.wrap_i64 i32.const 32768 i32.and
  local.get $e i32.or i32.store16 offset=8)
