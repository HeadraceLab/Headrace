<?php

namespace App\Models;

use App\Http\Controllers\BookingController;
use Illuminate\Database\Eloquent\Model;

class Invoice extends Model
{
    public function bookings()
    {
        return (new BookingController())->index();
    }
}
