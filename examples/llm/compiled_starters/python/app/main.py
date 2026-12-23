import json
import os
import struct
import sys


def main():
    if len(sys.argv) < 3:
        print("Usage: ./your_program.sh <command> <model directory> ...", file=sys.stderr)
        sys.exit(1)
    command, directory, *args = sys.argv[1:]

    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    if command == "tensors":
        # Uncomment the code below to pass the first stage
        # with open(os.path.join(directory, "model.safetensors"), "rb") as f:
        #     # The file starts with the size of the header, as a 64-bit little-endian number.
        #     (size,) = struct.unpack("<Q", f.read(8))
        #     header = json.loads(f.read(size))
        #
        # for name, tensor in sorted(header.items()):
        #     if name != "__metadata__":
        #         print(name, tensor["dtype"], "x".join(str(n) for n in tensor["shape"]))
        pass
    else:
        print(f"Unknown command: {command}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
