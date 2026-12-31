<?php

namespace App\Console\Commands;

use App\Models\Booking;
use Illuminate\Console\Command;

class PruneBookings extends Command
{
    protected $signature = 'bookings:prune';

    public function handle(): void
    {
        Booking::where('room', '')->delete();
    }
}
