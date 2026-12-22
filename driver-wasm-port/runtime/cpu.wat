;; Runtime support linked into each offline image. Regions above 64 MiB
;; belong to the translator. Guest pages carry read/write/execute bits.
(memory (export "memory") 2048 2048 shared)
(global $fs (export "fs") (mut i32) (i32.const 0))
(global $flags (export "flags") (mut i32) (i32.const 514))
(global $ip (export "ip") (mut i32) (i32.const 0))
(global $fault (export "fault") (mut i32) (i32.const 0))
(global $bad (export "bad") (mut i32) (i32.const 0))
(global $steps (export "steps") (mut i32) (i32.const 0))
(func $check (param $p i32) (param $n i32) (param $mode i32) (param $pc i32) (result i32)
  (local $end i32)
  local.get $p local.get $n i32.add i32.const 1 i32.sub local.set $end
  (if (i32.or (i32.ge_u (local.get $end) (i32.const 67108864)) (i32.lt_u (local.get $end) (local.get $p)))
    (then local.get $mode global.set $fault))
  (if (i32.eqz (global.get $fault)) (then
    (if (i32.eqz (i32.and (local.get $mode) (i32.and
        (i32.load8_u offset=32768 (i32.shr_u (local.get $p) (i32.const 12)))
        (i32.load8_u offset=32768 (i32.shr_u (local.get $end) (i32.const 12))))))
      (then local.get $mode global.set $fault))))
  (if (global.get $fault) (then local.get $p global.set $bad local.get $pc global.set $ip unreachable))
  local.get $p)
;; EFLAGS: compute arithmetic status bits at original operand width.
(func $alu (param $a i32)(param $b i32)(param $r i32)(param $bits i32)(param $kind i32)
 (local $sign i32)(local $mask i32)(local $carry i32)(local $of i32)(local $f i32)
 i32.const 1 local.get $bits i32.const 1 i32.sub i32.shl local.set $sign
 local.get $sign i32.const 1 i32.sub local.get $sign i32.or local.set $mask
 local.get $r local.get $mask i32.and local.set $r
 global.get $flags i32.const -2262 i32.and local.set $f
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
 local.get $r i32.const 255 i32.and i32.popcnt i32.const 1 i32.and i32.eqz i32.const 2 i32.shl i32.or
 global.set $flags)
(func $shiftFlags (param $a i32)(param $c i32)(param $r i32)(param $bits i32)(param $right i32)
 (local $carry i32)(local $of i32)
 (if (i32.eqz (local.get $c)) (then return))
 local.get $a i32.const 0 local.get $r local.get $bits i32.const 0 call $alu
 local.get $a
 (select (i32.sub (local.get $c) (i32.const 1)) (i32.sub (local.get $bits) (local.get $c)) (local.get $right))
 i32.shr_u i32.const 1 i32.and local.set $carry
 local.get $r local.get $a i32.xor local.get $bits i32.const 1 i32.sub i32.shr_u i32.const 1 i32.and
 i32.const 11 i32.shl local.set $of
 global.get $flags local.get $carry i32.or local.get $of i32.or global.set $flags)
(global $cw (export "cw") (mut i32) (i32.const 895))
(global $sw (export "sw") (mut i32) (i32.const 0))
(global $mxcsr (export "mxcsr") (mut i32) (i32.const 8064))
