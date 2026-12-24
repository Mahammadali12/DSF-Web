;; PE-specific optimization for the loop at 00bc7314. No side effects until
;; a clean prefix is proven. Leave the last clean record to the lifted block
;; so all transient registers and stack writes survive even on a later fault.
(global $skipped (export "skipped") (mut i32) (i32.const 0))
(func $readable (param $p i32) (param $n i32) (result i32)
  (local $last i32)
  ;; A conservative alias guard excludes the active stack scratch range.
  (if (i32.gt_u (local.get $p) (i32.sub (i32.const 1073741824) (local.get $n)))
    (then (return (i32.const 0))))
  local.get $p local.get $n i32.add local.set $last
  (if (i32.and (i32.lt_u (local.get $p) (i32.add (global.get $esp) (i32.const 48)))
               (i32.gt_u (local.get $last) (global.get $esp))) (then (return (i32.const 0))))
  local.get $p i32.const 12 i32.shr_u local.set $p
  (loop $page
    (if (i32.eqz (i32.and (i32.load8_u offset=1124073472 (local.get $p)) (i32.const 1)))
      (then (return (i32.const 0))))
    local.get $p i32.const 1 i32.add local.tee $p i32.const 12 i32.shl local.get $last i32.lt_u br_if $page)
  i32.const 1)
(func $prefix
 (local $i i32)(local $n i32)(local $src i32)(local $dst i32)(local $bank i32)
 (local $list i32)(local $item i32)(local $a i32)(local $b i32)(local $v i32)(local $m i32)
 (local $dirty v128)
 ;; Only enable for the loop state established by the original prologue.
 (if (i32.ge_u (global.get $esp) (i32.const 1073741776)) (then return))
 (if (i32.gt_u (i32.and (global.get $esp) (i32.const 4095)) (i32.const 4048)) (then return))
 (if (i32.ne (i32.load8_u offset=1124073472 (i32.shr_u (global.get $esp) (i32.const 12))) (i32.const 3)) (then return))
 (if (i32.ne (global.get $eax) (i32.load offset=28 (global.get $esp))) (then return))
 (if (i32.ne (global.get $ecx) (i32.load offset=20 (global.get $esp))) (then return))
 i32.const 44 global.get $esp i32.add i32.load local.set $n
 (if (i32.or (i32.gt_u (local.get $n) (i32.const 4096))
             (i32.ge_u (i32.add (global.get $ecx) (i32.const 2)) (local.get $n))) (then return))
 (if (i32.gt_u (global.get $ecx) (local.get $n)) (then return))
 (if (i32.eqz (call $readable (global.get $eax) (i32.const 20))) (then return))
 global.get $eax i32.load offset=16 local.set $list
 (if (i32.eqz (call $readable (local.get $list) (i32.shl (local.get $n) (i32.const 3)))) (then return))
 global.get $ecx local.set $i
 local.get $list local.get $i i32.const 3 i32.shl i32.add local.set $item
 local.get $item i32.load8_u offset=4 local.set $bank
 (if (i32.gt_u (global.get $esi) (i32.const 1073610752)) (then return))
 (if (i32.eqz (call $readable (i32.add (global.get $esi) (i32.const 0x18240)) (i32.const 0x1060))) (then return))
 global.get $esi local.get $bank i32.const 2 i32.shl i32.add local.tee $a i32.load offset=0x18240 local.set $dst
 local.get $a i32.load offset=0x1824c local.set $src
 (if (i32.eqz (call $readable (local.get $src) (i32.const 8192))) (then return))
 (if (i32.eqz (call $readable (local.get $dst) (i32.const 8192))) (then return))
 (block $stop (loop $next
   (br_if $stop (i32.ne (i32.load8_u offset=4 (local.get $item)) (local.get $bank)))
   local.get $item i32.load8_u offset=5 i32.const 5 i32.shl local.tee $a local.get $src i32.add local.set $v
   local.get $a local.get $dst i32.add local.set $a
   local.get $item i32.load8_u offset=6 i32.const 5 i32.shl local.get $dst i32.add local.set $b
   local.get $a i32.load offset=16 i32.eqz br_if $stop
   local.get $b i32.load offset=16 i32.eqz br_if $stop
   local.get $v i32.load offset=16 local.tee $m i32.const 255 i32.gt_u br_if $stop
   local.get $v v128.load local.get $a v128.load v128.xor
   local.get $v v128.load local.get $b v128.load v128.xor v128.or
   local.get $m i32.const 4 i32.shl global.get $esi i32.add v128.load offset=0x182a0
   v128.and v128.any_true br_if $stop
   local.get $item i32.const 8 i32.add local.set $item
   local.get $i i32.const 1 i32.add local.tee $i local.get $n i32.lt_u br_if $next))
 (if (i32.gt_u (local.get $i) (i32.add (global.get $ecx) (i32.const 1))) (then
    local.get $i i32.const 1 i32.sub local.set $i
    global.get $skipped local.get $i global.get $ecx i32.sub i32.add global.set $skipped
    local.get $i global.set $ecx
    global.get $esp local.get $i i32.store offset=20)))
