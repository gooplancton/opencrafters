This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

You start with a small HTTP server that works, but sends everything in plain
text. In this challenge you'll put TLS 1.3 under it, so that it can serve
`https://` URLs. You'll write the protocol yourself, and take the cryptography
from a library. Along the way you'll learn what each cryptographic tool does,
and why TLS needs it.

**This server is for learning.** Don't put it on the internet: production TLS
servers have been reviewed and attacked for years, and yours hasn't.

# Passing the first stage

The entry point for your TLS implementation is in `{{user_editable_file}}`.
Study and uncomment the relevant code, then run the command below to run the
tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. Ensure you have `{{required_executable}}` installed locally.
1. Run `./your_program.sh --port 4433 --cert cert.pem --key key.pem` to run
   your server. The TLS part is in `{{user_editable_file}}`.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.

# Trying your server yourself

Without `--cert` and `--key`, the program is a plain HTTP server:

```sh
./your_program.sh --port 8080
curl http://localhost:8080/
```

For HTTPS you need a certificate and a private key. This makes a pair for
`localhost`:

```sh
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
  -keyout key.pem -out cert.pem -days 30 \
  -subj /CN=localhost -addext subjectAltName=DNS:localhost
```

Even before your server is finished, `openssl s_client` can show how far the
handshake gets:

```sh
openssl s_client -connect localhost:4433 -tls1_3 -groups X25519 -msg
```

And once it is:

```sh
curl --cacert cert.pem https://localhost:4433/
```
