BLOOD ?= blood
SPIRV_VAL ?= spirv-val
ARGS ?=
VIDEO ?= out/bcompute.mp4
FRAMES ?= 180
MATERIALS := water sand snow

.PHONY: all sim viewer mac-app export shaders validate-spv check compare bench bench-materials run preview release-check
.NOTPARALLEL:

all: sim viewer export

sim:
	mkdir -p build
	$(BLOOD) build sim.main --release -o build/sim

viewer:
	mkdir -p build
	$(BLOOD) build viewer.main --release -o build/viewer

mac-app: viewer
	mkdir -p build/bcompute.app/Contents/MacOS build/bcompute.app/Contents/Resources
	cp apps/view/macos/Info.plist build/bcompute.app/Contents/Info.plist
	cp apps/view/macos/Icon.icns build/bcompute.app/Contents/Resources/Icon.icns
	cp build/viewer build/bcompute.app/Contents/MacOS/bcompute
	codesign --force --sign - --timestamp=none build/bcompute.app
	codesign --verify --strict build/bcompute.app

export:
	mkdir -p build
	$(BLOOD) build demo.main --release -o build/export

shaders: export
	./build/export

# Optional independent validation with Khronos SPIRV-Tools.
validate-spv: shaders
	@set -e; for file in out/*.spv; do "$(SPIRV_VAL)" --target-env vulkan1.2 "$$file"; done

check:
	$(BLOOD) check
	$(BLOOD) lint pkg apps
	$(BLOOD) test pkg/mpm/pic/ir_tests.blood pkg/mpm/tile_tests.blood \
		pkg/bcompute-gpu/timestamps.blood pkg/bcompute-gpu/timestamps_tests.blood \
		pkg/bcompute-gpu/queue.blood --skip-tag gpu

# Optional hardware check. Exercise an incomplete group and the spatial permutation.
compare: sim
	@set -e; for m in $(MATERIALS); do \
		./build/sim --material $$m -n 20003 --sphere --steps 600 --mode fixed --dump build/$$m-direct.ply; \
		./build/sim --material $$m -n 20003 --sphere --steps 600 --mode tiled --rebin 32 --dump build/$$m-tiled.ply; \
		cmp build/$$m-direct.ply build/$$m-tiled.ply; \
	done
	$(BLOOD) test pkg/mpm-gpu/packed_tests.blood --release

bench: sim
	./build/sim --sphere --steps 1200 --repeat 5 $(ARGS)

bench-materials: sim viewer
	@set -e; for m in $(MATERIALS); do \
		./build/sim --material $$m -n 1000000 --side 128 --sphere --steps 3000 --batch 16 --repeat 3; \
	done
	@set -e; for m in $(MATERIALS); do \
		./build/viewer --material $$m -n 1000000 --side 128 --benchmark --frames 750; \
	done

run: viewer
	./build/viewer $(ARGS)

preview: viewer
	mkdir -p out
	@test ! -e "$(VIDEO)" || { echo "Already exists: $(VIDEO). Use make preview VIDEO=out/another.mp4"; exit 1; }
	./build/viewer --stream --frames $(FRAMES) $(ARGS) | ffmpeg -hide_banner -loglevel error -f rawvideo -pixel_format rgba -video_size 1280x960 -framerate 30 -i pipe:0 -an -c:v libx264 -preset medium -crf 16 -pix_fmt yuv420p -movflags +faststart -n "$(VIDEO)"

# Run before tagging: make release-check TAG=v0.1.0
release-check:
	@set -e; v="$(TAG)"; v="$${v#v}"; test -n "$$v" || { echo "usage: make release-check TAG=v0.1.0"; exit 1; }; \
	for f in pkg/*/package.blood; do grep -qF "version: \"$$v\"" $$f || { echo "$$f: version is not $$v"; exit 1; }; done; \
	grep -qF "## [$$v]" CHANGELOG.md || { echo "CHANGELOG.md: no section [$$v]"; exit 1; }
