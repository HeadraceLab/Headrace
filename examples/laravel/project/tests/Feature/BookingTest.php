<?php

namespace Tests\Feature;

use Tests\TestCase;

class BookingTest extends TestCase
{
    public function testTheBookingsAreListed(): void
    {
        $this->get('/bookings')->assertOk();
    }
}
