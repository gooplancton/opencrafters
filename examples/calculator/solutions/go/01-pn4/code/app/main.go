package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
	"strings"
)

// Ensures gofmt doesn't remove the "strconv" import in stage 1 (feel free to remove this!)
var _ = strconv.ParseFloat

func main() {
	line, _ := bufio.NewReader(os.Stdin).ReadString('\n')
	line = strings.TrimSpace(line)

	number, err := strconv.ParseFloat(line, 64)
	if err != nil {
		os.Exit(1)
	}
	fmt.Println(number)
}
