# Compila o alvo em cada par compilador × nível de otimização.
# shortcut: x86-64 apenas (o arm-none-eabi-gcc não está instalado); trocar para Cortex-M4 quando houver toolchain ARM.
CCS  := gcc clang
OPTS := O0 O1 O2 O3 Os
FLAGS := -ffreestanding -nostdlib -static -fno-pic -fno-stack-protector \
         -fcf-protection=none -Wl,--build-id=none -Wl,-e,poly_frommsg

ELFS := $(foreach c,$(CCS),$(foreach o,$(OPTS),build/$(c)-$(o).elf))

all: $(ELFS)

build/%.elf: src/poly_frommsg.c
	@mkdir -p build
	$(word 1,$(subst -, ,$*)) -$(word 2,$(subst -, ,$*)) $(FLAGS) $< -o $@

clean:
	rm -rf build

.PHONY: all clean
