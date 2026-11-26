WIRE := custom_components/hello_sense/protocol/wire

## run the tests
test:
	.venv/bin/pytest -q

## regenerate the protobuf code from proto/sense.proto
wire:
	.venv/bin/python -m grpc_tools.protoc -I proto --python_out=$(WIRE) proto/sense.proto

.PHONY: test wire
