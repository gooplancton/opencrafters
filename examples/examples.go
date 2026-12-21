// Package examples embeds the example courses, so that `opencrafters serve`
// can offer them without a checkout of this repository.
package examples

import "embed"

// FS holds every course directory in examples/ (all: keeps dotfiles such as
// .codecrafters/ and .gitignore).
//
//go:embed all:calculator all:fast-decoder all:fpga-feed-handler all:tick-to-trade all:uart
var FS embed.FS
