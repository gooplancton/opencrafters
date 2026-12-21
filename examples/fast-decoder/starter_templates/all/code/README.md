This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

Exchanges publish market data as UDP multicast packets encoded with
[FAST](https://www.fixtrading.org/standards/fast/) (FIX Adapted for STreaming).
In this challenge you'll build a decoder that reads packet captures (`.pcap`
files) and decodes the FAST messages inside them into FIX `tag=value` pairs.
Along the way you'll learn about the pcap format, Ethernet, IPv4 and UDP
headers, stop-bit encoding, presence maps, templates and field operators.

# Passing the first stage

The entry point for your decoder is in `{{user_editable_file}}`. Study and
uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. Ensure you have `{{required_executable}}` installed locally.
1. Run `./your_program.sh <command> <file>` to run your program, which is
   implemented in `{{user_editable_file}}`.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.

The tester writes the captures and templates it generates to
`$TMPDIR/opencrafters-fast-decoder/<stage>/`. Open them in
[Wireshark](https://www.wireshark.org/) to see what your decoder should find.
