This is a starting point for {{language_name}} solutions to the
"{{course_name}}" challenge on [OpenCrafters](https://github.com/gooplancton/opencrafters).

A market maker always offers to buy and to sell, and lives on the small
difference between the two prices. In this challenge you'll build one that
trades in simulated markets. Along the way you'll learn about order books,
inventory risk, adverse selection and hedging. No knowledge of finance needed.

# Passing the first stage

The entry point for your market maker is in `{{user_editable_file}}`. Study and
uncomment the relevant code, then run the command below to run the tests:

```sh
git commit -am "pass 1st stage" # any msg
git push origin master
```

Time to move on to the next stage!

# Stage 2 & beyond

Note: This section is for stages 2 and beyond.

1. Ensure you have `{{required_executable}}` installed locally.
1. Run `./your_program.sh <command>` to run your program, which is implemented
   in `{{user_editable_file}}`. Type or paste a JSON message to see its reply.
1. Run `opencrafters test` to test your changes without committing them, and
   `opencrafters submit` (or `git push origin master`) to submit them.

Anything you print to stderr shows up in the test output, so you can log what
your market maker is thinking (only the first 60 lines are shown).
