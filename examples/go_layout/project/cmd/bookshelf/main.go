// Command bookshelf lists the books of the catalog.
package main

import (
	"fmt"

	"example.com/bookshelf/internal/catalog"
)

func main() {
	for _, book := range catalog.Default().Books() {
		fmt.Println(book)
	}
}
