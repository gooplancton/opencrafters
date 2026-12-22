This is a starting point for Rust solutions to the
"Build your own QR code reader" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

QR codes pack text into a grid of black and white squares that a camera can
read from any angle, even when part of the grid is missing. In this challenge
you'll build a program that finds a QR code in an image and prints the text
inside. Along the way you'll learn about image thresholding, bit packing,
Reed-Solomon error correction and perspective transforms.

# Passing the first stage

The entry point for your reader is in `src/main.rs`. Study and
uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. Ensure you have `cargo (1.80+)` installed locally.
1. Run `./your_program.sh <command> <image.pgm>` to run your program, which is
   implemented in `src/main.rs`.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.

The tester writes the images it generates to
`$TMPDIR/opencrafters-qr-reader/<stage>/`. Most image viewers can open `.pgm`
files, and your phone can probably scan them. To make your own, convert any
picture with [ImageMagick](https://imagemagick.org):

```sh
magick photo.jpg -colorspace gray -resize 800x800 -depth 8 photo.pgm
```
