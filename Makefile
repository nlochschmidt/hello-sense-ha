WIRE := custom_components/hello_sense/protocol/wire
BRAND := custom_components/hello_sense/brand

## run the tests
test:
	.venv/bin/pytest -q

## regenerate the protobuf code from proto/sense.proto
wire:
	.venv/bin/python -m grpc_tools.protoc -I proto --python_out=$(WIRE) proto/sense.proto

## render the integration's icons from brand/icon.svg (macOS: sips reads SVG)
brand:
	sips -s format png -z 256 256 brand/icon.svg --out $(BRAND)/icon.png
	sips -s format png -z 512 512 brand/icon.svg --out $(BRAND)/icon@2x.png

.PHONY: test wire brand
