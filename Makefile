.PHONY: host qnx test clean
CFLAGS = -std=c11 -O2 -Wall -Wextra -Werror
QNX_VARIANT ?= gcc_ntox86_64
host:
	mkdir -p build/host
	$(CC) $(CFLAGS) src/pulsewatch.c -o build/host/pulsewatch
qnx:
	mkdir -p build/$(QNX_VARIANT)
	qcc -V$(QNX_VARIANT) $(CFLAGS) src/pulsewatch.c -o build/$(QNX_VARIANT)/pulsewatch
test: host
	python3 tests/test_cli.py build/host/pulsewatch
clean:
	rm -rf build
