// Package catalog keeps the books of the shelf.
package catalog

import "example.com/bookshelf/pkg/isbn"

// Catalog holds books by ISBN.
type Catalog struct {
	books []string
}

// Default is a catalog with one book.
func Default() *Catalog {
	return &Catalog{books: []string{isbn.Format("9780131103627")}}
}

// Books lists the books.
func (c *Catalog) Books() []string {
	return c.books
}
