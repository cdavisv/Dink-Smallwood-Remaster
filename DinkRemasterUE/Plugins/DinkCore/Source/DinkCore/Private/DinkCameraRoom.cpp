#include "DinkCameraRoom.h"

namespace DinkCameraRoom
{
double DoorFraction(const FVector& PivotFromDoor, const FVector& Ray, double Yaw, double Width, double Margin)
{
	// Thresholds face local +Y. Reject rays looking away from this exit
	// and rays beside the frame, including the other wing of an L room.
	const FRotator Rotation(0., Yaw, 0.);
	const FVector P = Rotation.UnrotateVector(PivotFromDoor);
	const FVector D = Rotation.UnrotateVector(Ray);
	if (D.Y <= UE_KINDA_SMALL_NUMBER || P.Y > Margin || P.Y + D.Y <= -Margin) return 1.;
	const double T = FMath::Clamp((-Margin - P.Y) / D.Y, 0., 1.);
	// The trim overhangs the 320 cm opening by 30 cm on each side.
	return FMath::Abs(P.X + T * D.X) <= Width * (190. / 320.) + Margin ? T : 1.;
}


bool FindOpenPixel(const TBitArray<>& Solid, int32 Width, int32 Height, int32 SeedX, int32 SeedY, int32 SearchRadius, int32& OutX, int32& OutY)
{
	if (Width <= 0 || Height <= 0 || Solid.Num() != Width * Height) return false;
	int64 Best = TNumericLimits<int64>::Max();
	for (int32 Y = FMath::Max(0, SeedY - SearchRadius); Y <= FMath::Min(Height - 1, SeedY + SearchRadius); ++Y)
		for (int32 X = FMath::Max(0, SeedX - SearchRadius); X <= FMath::Min(Width - 1, SeedX + SearchRadius); ++X)
		{
			if (Solid[Y * Width + X]) continue;
			const int64 D = int64(X - SeedX) * (X - SeedX) + int64(Y - SeedY) * (Y - SeedY);
			if (D < Best) { Best = D; OutX = X; OutY = Y; }
		}
	return Best != TNumericLimits<int64>::Max();
}

bool BuildRoom(const TBitArray<>& Solid, int32 Width, int32 Height, int32 SeedX, int32 SeedY, TBitArray<>& OutRoom)
{
	OutRoom.Reset();
	if (Width <= 0 || Height <= 0 || Solid.Num() != Width * Height || SeedX < 0 || SeedY < 0 || SeedX >= Width || SeedY >= Height ||
		Solid[SeedY * Width + SeedX]) return false;
	// 1. the open pixels joined to the seed (4-neighbours); reaching the edge means no closed room
	TBitArray<> Open(false, Width * Height);
	TArray<int32> Stack;
	Stack.Add(SeedY * Width + SeedX); Open[Stack[0]] = true;
	while (!Stack.IsEmpty())
	{
		const int32 I = Stack.Pop(EAllowShrinking::No);
		const int32 X = I % Width, Y = I / Width;
		if (X == 0 || Y == 0 || X == Width - 1 || Y == Height - 1) return false;
		for (const int32 N : {I - 1, I + 1, I - Width, I + Width})
			if (!Solid[N] && !Open[N]) { Open[N] = true; Stack.Add(N); }
	}
	// 2. everything the screen's border reaches without crossing that region is outside; the rest (the region and its islands) is the room
	TBitArray<> Outside(false, Width * Height);
	auto Seed = [&](int32 I) { if (!Open[I] && !Outside[I]) { Outside[I] = true; Stack.Add(I); } };
	for (int32 X = 0; X < Width; ++X) { Seed(X); Seed((Height - 1) * Width + X); }
	for (int32 Y = 0; Y < Height; ++Y) { Seed(Y * Width); Seed(Y * Width + Width - 1); }
	while (!Stack.IsEmpty())
	{
		const int32 I = Stack.Pop(EAllowShrinking::No);
		const int32 X = I % Width, Y = I / Width;
		if (X > 0) Seed(I - 1);
		if (X < Width - 1) Seed(I + 1);
		if (Y > 0) Seed(I - Width);
		if (Y < Height - 1) Seed(I + Width);
	}
	OutRoom.Init(false, Width * Height);
	for (int32 I = 0; I < Width * Height; ++I) OutRoom[I] = !Outside[I];
	return true;
}

void ExtendToWalls(TBitArray<>& Room, int32 Width, int32 Height, const FIntRect& Walls, const TBitArray<>& Tall, int32 Reach)
{
	if (Width <= 0 || Height <= 0 || Room.Num() != Width * Height) return;
	const FIntRect In(FMath::Max(Walls.Min.X, 0), FMath::Max(Walls.Min.Y, 0), FMath::Min(Walls.Max.X, Width), FMath::Min(Walls.Max.Y, Height));
	const bool bTall = Tall.Num() == Width * Height;
	auto Take = [&](int32 I) { if (bTall && Tall[I]) return false; Room[I] = true; return true; };
	// one column or row: from its outermost room pixels out to the walls
	auto Line = [&](int32 From, int32 To, auto At)
	{
		int32 First = INDEX_NONE, Last = INDEX_NONE;
		for (int32 I = From; I < To; ++I) if (Room[At(I)]) { if (First == INDEX_NONE) First = I; Last = I; }
		if (First == INDEX_NONE) return;
		if (First - From <= Reach) for (int32 I = First - 1; I >= From && Take(At(I)); --I) {}
		if (To - 1 - Last <= Reach) for (int32 I = Last + 1; I < To && Take(At(I)); ++I) {}
	};
	for (int32 X = In.Min.X; X < In.Max.X; ++X) Line(In.Min.Y, In.Max.Y, [&](int32 Y) { return Y * Width + X; });
	for (int32 Y = In.Min.Y; Y < In.Max.Y; ++Y) Line(In.Min.X, In.Max.X, [&](int32 X) { return Y * Width + X; });   // and the corners
}
}
