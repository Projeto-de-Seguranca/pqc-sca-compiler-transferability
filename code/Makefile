# Compila cada alvo (src/poly_<alvo>.c) em cada arquitetura × compilador × nível de otimização.
# Cortex-M4: precisa do Arm GNU Toolchain (arm-none-eabi-*) no PATH ou em ARMGCC.
ARMGCC ?= $(firstword $(wildcard $(HOME)/.local/opt/armgcc/*/bin/))
TARGETS := frommsg tomsg
OPTS := O0 O1 O2 O3 Os

COMMON := -ffreestanding -fno-pic -fno-stack-protector
CC_x86_gcc   := gcc $(COMMON) -fcf-protection=none
CC_x86_clang := clang $(COMMON) -fcf-protection=none
CC_m4_gcc    := $(ARMGCC)arm-none-eabi-gcc $(COMMON) -mcpu=cortex-m4 -mthumb
CC_m4_clang  := clang $(COMMON) --target=thumbv7em-none-eabi -mcpu=cortex-m4 -mthumb
LD_x86 := ld
LD_m4  := $(ARMGCC)arm-none-eabi-ld

ELFS := $(foreach t,$(TARGETS),$(foreach a,x86 m4,$(foreach c,gcc clang,$(foreach o,$(OPTS),build/$(t)/$(a)/$(c)-$(o).elf))))

all: $(ELFS)

# build/<alvo>/<arch>/<cc>-<opt>.elf
.SECONDEXPANSION:
build/%.elf: src/poly_$$(firstword $$(subst /, ,$$*)).c
	@mkdir -p $(@D)
	$(eval T := $(word 1,$(subst /, ,$*)))
	$(eval A := $(word 2,$(subst /, ,$*)))
	$(eval V := $(subst -, ,$(notdir $*)))
	$(CC_$(A)_$(word 1,$(V))) -$(word 2,$(V)) -c $< -o $(@:.elf=.o)
	$(LD_$(A)) -static -e poly_$(T) --build-id=none $(@:.elf=.o) -o $@

clean:
	rm -rf build

.PHONY: all clean
