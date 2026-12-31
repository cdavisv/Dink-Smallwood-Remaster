#pragma once

#include "CoreMinimal.h"
#include "DinkLayout.h"

/** Keep a single return location. Only a discontinuous camera move replaces
 * it. Door preparation can use the other window without deleting the last field. */
struct FDinkGrassReturn
{
	TOptional<FVector> Current, Previous;
	double LastVisit = 0., PreviousVisit = 0.;

	void Follow(const FVector& Focus, double Size, double Now)
	{
		if (Current && FVector::DistSquared2D(Focus, *Current) > FMath::Square(3. * Size))
		{
			Previous = Current;
			PreviousVisit = LastVisit;
		}
		Current = Focus;
		LastVisit = Now;
	}

	// Keep one departure view for quick returns. A long indoor stay
	// expires it even if no new exterior has replaced the old field.
	const FVector* WarmView(double Now, bool bSuspended) const
	{
		const auto& Field = bSuspended ? Current : Previous;
		return Field && Now - (bSuspended ? LastVisit : PreviousVisit) < 3. ? &Field.GetValue() : nullptr;
	}

	bool Contains(const FBox2D& Area, double Radius) const
	{
		return Previous && Area.ComputeSquaredDistanceToPoint(FVector2D(*Previous)) <= Radius * Radius;
	}
};

/** Combine four 8 m planting cells into one rendering batch per mesh.
 * The keys stay in planting coordinates, including west and north of zero. */
struct FDinkGrassBatch
{
	static FIntPoint Origin(FIntPoint Cell)
	{
		return FIntPoint(Cell.X & ~1, Cell.Y & ~1);
	}
	static FIntPoint Child(FIntPoint Origin, int32 N)
	{
		return Origin + FIntPoint(N & 1, N >> 1);
	}
	static FBox2D Bounds(FIntPoint Origin, double Size, bool bGrouped)
	{
		const FVector2D Min(Origin.X * Size, Origin.Y * Size);
		return FBox2D(Min, Min + FVector2D(bGrouped ? Size * 2. : Size));
	}
	static bool CastsShadow(FIntPoint Origin, double Size, bool bGrouped, const FVector2D& Eye, double Radius)
	{
		// Distance to the nearest of the four planting centres.
		const FVector2D Mid = Bounds(Origin, Size, bGrouped).GetCenter();
		const FVector2D Offset = (Eye - Mid).GetAbs() - FVector2D(bGrouped ? Size * .5 : 0.);
		return Offset.SizeSquared() < FMath::Square(Radius + Size * .5);
	}
};

/** Rank the grouped planting cells shared by expensive outdoor screens.
 * Fitted props are a proxy for entry work. No collision is activated here. */
struct FDinkGrassWarmup
{
	TMap<FIntPoint, double> Scores;

	void AddScreen(FVector2D Centre, int32 Bodies, double CellCm, double Range)
	{
		if (Bodies <= 0 || Range <= 0.) return;
		const double Width = 2. * CellCm;
		const int32 LastX = FMath::FloorToInt32((Centre.X + Range) / Width);
		const int32 LastY = FMath::FloorToInt32((Centre.Y + Range) / Width);
		for (int32 Y = FMath::FloorToInt32((Centre.Y - Range) / Width); Y <= LastY; ++Y)
			for (int32 X = FMath::FloorToInt32((Centre.X - Range) / Width); X <= LastX; ++X)
			{
				const FIntPoint Key(2 * X, 2 * Y);
				const FVector2D Mid = FDinkGrassBatch::Bounds(Key, CellCm, true).GetCenter();
				const double Weight = 1. - FVector2D::DistSquared(Centre, Mid) / FMath::Square(Range);
				if (Weight > 0.) Scores.FindOrAdd(Key) += Bodies * Weight;
			}
	}

	template <typename Eligible>
	TArray<FIntPoint> Select(int32 Limit, Eligible&& CanPlant) const
	{
		TArray<FIntPoint> Keys;
		for (const auto& Pair : Scores)
			if (CanPlant(Pair.Key)) Keys.Add(Pair.Key);
		Keys.Sort([&](FIntPoint A, FIntPoint B)
		{
			const double Left = Scores.FindChecked(A), Right = Scores.FindChecked(B);
			if (Left != Right) return Left > Right;
			return A.X != B.X ? A.X < B.X : A.Y < B.Y;
		});
		if (Keys.Num() > Limit) Keys.SetNum(Limit);
		return Keys;
	}
};

/** Choose once after the scenery meshes have loaded. Keep the default
 * when the preloaded static geometry would occupy over half the pool. */
struct FDinkTravelGpuBudget
{
	static int32 GeometryPoolMB(uint64 PageBytes)
	{
		return PageBytes <= 64ull * 1024 * 1024 ? 128 : 512;
	}
};

/** Always maintain a disc around the camera. Beyond its one-cell margin,
 * keep a narrower patch warm along the actual path, even when strafing. */
struct FDinkGrassWindow
{
	/** Spend idle headroom only on a cold arrival. The previous game thread
	 * must have finished early, even if rendering delayed the frame. */
	static float IdleAllowance(float BaseMs, float BoostMs, int32 Pending, double FrameSeconds, float GameMs, float RenderMs)
	{
		const float Idle = FMath::Clamp(BoostMs, 0.f, BaseMs * .5f);
		if (Pending > 0 && GameMs > 0.f)
		{
			const float Limit = FrameSeconds <= .018 ? 16.f : FMath::Min(16.f, RenderMs - 1.f);
			const float Spare = Limit - GameMs;
			return FMath::Clamp(Spare, 0.f, FMath::Min3(3.f, BaseMs, 3.f * Idle));
		}
		return FrameSeconds <= .018 ? Idle : 0.f;
	}

	// At 15 fps a cold landing can have just five frames to register 49
	// groups. Only lift the count limit for ready, visible work inside
	// the existing time allowance. Preserve the old 215 + 8 high water mark.
	static int32 ArrivalLimit(int32 Resident, double FrameSeconds, float GameMs, float RenderMs)
	{
		// A cold view can alternate between 16 and 25 fps. Avoid dropping
		// straight from twelve to eight while ready jobs still fit.
		if (FrameSeconds < .038 || RenderMs < 30.f || GameMs <= 0.f || GameMs >= 14.f) return 8;
		const int32 Limit = FrameSeconds >= .050 && RenderMs >= 40.f && GameMs < 12.f ? 12 : 10;
		return FMath::Clamp(223 - Resident, 8, Limit);
	}

	// Keep retirement out of a cold fill. Above the retirement threshold
	// the arrival count always falls back to eight.
	static int32 RetireLimit(int32 Resident, bool bArriving)
	{
		if (Resident >= 216) return 8;
		return bArriving ? 0 : 2;
	}

	// A low render rate otherwise reduces prefetch throughput exactly
	// when the character covers more ground per frame. Keep the same
	// time budget and never try to make up a whole hitch in one tick.
	static int32 AdvanceLimit(double FrameSeconds, float GameMs, float RenderMs, float GpuMs = 0.f)
	{
		// The render thread can finish long before a saturated GPU.
		// Require a slow frame too, since the GPU sample can lag the view.
		if (GameMs <= 0.f || FMath::Max(RenderMs, GpuMs) < 20.f) return 1;
		// A long render thread can leave room for one more completed
		// batch even with busy gameplay. Require direct CPU timings
		// here, since a stale GPU sample alone cannot justify the work.
		if (GameMs >= 12.f)
			return FrameSeconds >= .040 && GameMs < 18.f && RenderMs >= GameMs + 18.f ? 2 : 1;
		// At 30–40 fps a single publication per frame falls behind on short
		// legs. Only take a second ready group when gameplay has ample slack.
		if (FrameSeconds < .032) return FrameSeconds >= .025 && GameMs < 9.f ? 2 : 1;
		// At 23–25 fps there may be fewer than 30 ticks before the next
		// border. A GPU below 32 ms can still leave most of a frame free.
		if (FrameSeconds >= .050 || (FrameSeconds >= .040 && (GpuMs >= 32.f || GameMs < 9.f))) return 3;
		return 2;
	}

	// Each successive disc adds up to two cells along the actual path.
	// Keep old disc centres stable when extending the outermost request.
	static constexpr int32 PatchCount = 11;
	static FVector2D Lead(FVector2D Velocity, double Size, int32 Index = PatchCount - 1)
	{
		return (Velocity * (4. + 3. * Index)).GetClampedToMaxSize((3. + 2. * Index) * Size);
	}

	FDinkGrassWindow(FVector2D InEye, double InCellCm, double DrawCm, FVector2D Travel = FVector2D::ZeroVector, bool bPredict = true)
		: Eye(InEye), Ahead(Eye + Travel.GetClampedToMaxSize(InCellCm)), CellCm(InCellCm),
		  DrawSq(FMath::Square(DrawCm)), PrefetchSq(FMath::Square(DrawCm + CellCm)),
		  KeepSq(FMath::Square(DrawCm + 2. * CellCm))
	{
		const FVector2D Offset = Lead(Travel, CellCm, 0);
		bExtended = bPredict && Offset.SizeSquared() > CellCm * CellCm;
		// Overlapping discs keep the earlier approach regions intact.
		// At full speed their centres are two cells apart. Reversals retain
		// the entire ordinary buffer on the new leading side.
		// Only extend the search rectangle on the side we travel towards.
		const FVector2D Margin(DrawCm + 2. * CellCm);
		Search = FBox2D(Eye - Margin, Eye + Margin);
		if (bExtended)
		{
			Direction = Offset.GetSafeNormal();
			const FVector2D Base = Eye + Direction * (DrawCm - 2. * CellCm);
			for (int32 I = 0; I < PatchCount; ++I)
				Patches[I] = Base + Lead(Travel, CellCm, I);
			const FVector2D& End = Patches[PatchCount - 1];
			Search += End - FVector2D(3. * CellCm);
			Search += End + FVector2D(3. * CellCm);
		}
	}

	bool Keep(FIntPoint Cell, bool bGrouped = false) const
	{
		const FBox2D Bounds = FDinkGrassBatch::Bounds(Cell, CellCm, bGrouped);
		return Bounds.ComputeSquaredDistanceToPoint(Eye) <= KeepSq ||
			(bExtended && InPatch(Bounds, 4.));
	}

	/** Measurement excludes every cell the original one-second window would request. */
	bool BeyondOldLead(FIntPoint Cell) const
	{
		if (!bExtended) return false;
		const FBox2D Bounds = Box(Cell);
		return Bounds.ComputeSquaredDistanceToPoint(Eye) > PrefetchSq &&
			Bounds.ComputeSquaredDistanceToPoint(Ahead) > PrefetchSq &&
			InPatch(Bounds, 3.);
	}

	// Call only for a cell already known to be beyond the one-second lead.
	bool BeyondFirstPatch(FIntPoint Cell) const
	{
		return Box(Cell).ComputeSquaredDistanceToPoint(Patches[0]) > FMath::Square(3. * CellCm);
	}

	// Subset of BeyondFirstPatch that the seven-second lead could not reach.
	bool BeyondSecondPatch(FIntPoint Cell) const
	{
		return Box(Cell).ComputeSquaredDistanceToPoint(Patches[1]) > FMath::Square(3. * CellCm);
	}

	bool BeyondThirdPatch(FIntPoint Cell) const
	{
		return Box(Cell).ComputeSquaredDistanceToPoint(Patches[2]) > FMath::Square(3. * CellCm);
	}

	bool BeyondFourthPatch(FIntPoint Cell) const
	{
		return Box(Cell).ComputeSquaredDistanceToPoint(Patches[3]) > FMath::Square(3. * CellCm);
	}

	bool BeyondFifthPatch(FIntPoint Cell) const
	{
		return Box(Cell).ComputeSquaredDistanceToPoint(Patches[4]) > FMath::Square(3. * CellCm);
	}

	bool BeyondTwentyTwoSeconds(FIntPoint Cell) const { return BeyondPatchPair(Cell, 5); }
	bool BeyondTwentyEightSeconds(FIntPoint Cell) const { return BeyondPatchPair(Cell, 7); }

	bool InDrawRange(FIntPoint Cell) const { return Box(Cell).ComputeSquaredDistanceToPoint(Eye) <= DrawSq; }

	/** Index a footprint once. Include both cells on an exact edge, matching FBox2D::Intersect. */
	static void IndexBounds(TMap<FIntPoint, TArray<int32>>& Bins, double Size, const FBox2D& Bounds, int32 Index)
	{
		if (!Bounds.bIsValid) return;
		const int32 MaxX = FMath::FloorToInt32(Bounds.Max.X / Size), MaxY = FMath::FloorToInt32(Bounds.Max.Y / Size);
		for (int32 Y = FMath::CeilToInt32(Bounds.Min.Y / Size) - 1; Y <= MaxY; ++Y)
			for (int32 X = FMath::CeilToInt32(Bounds.Min.X / Size) - 1; X <= MaxX; ++X)
				Bins.FindOrAdd(FIntPoint(X, Y)).Add(Index);
	}

	/** Test the closest point, not the centre. A corner of a cell can be visible across a seam. */
	template<typename Visitor>
	void Visit(Visitor&& VisitCell) const
	{
		const int32 FirstX = FMath::CeilToInt32(Search.Min.X / CellCm) - 1;
		const int32 FirstY = FMath::CeilToInt32(Search.Min.Y / CellCm) - 1;
		const int32 LastX = FMath::FloorToInt32(Search.Max.X / CellCm);
		const int32 LastY = FMath::FloorToInt32(Search.Max.Y / CellCm);
		for (int32 Y = FirstY; Y <= LastY; ++Y)
			for (int32 X = FirstX; X <= LastX; ++X)
			{
				const FIntPoint Cell(X, Y);
				const FBox2D Bounds = Box(Cell);
				const double D = Bounds.ComputeSquaredDistanceToPoint(Eye);
				if (D <= PrefetchSq || Bounds.ComputeSquaredDistanceToPoint(Ahead) <= PrefetchSq ||
					(bExtended && InPatch(Bounds, 3.)))
					VisitCell(Cell, D);
			}
	}

	/** Recompute priorities from this frame's view. No queued work survives a warp.
	 * Return the number of draw-distance cells still missing after the budget. */
	template<typename IsReady, typename BuildCell, typename Spent, typename Prepare = std::nullptr_t, typename Available = std::nullptr_t>
	int32 Fill(FVector2D Forward, bool bForceNear, IsReady&& Ready, BuildCell&& Build, Spent&& OutOfTime, bool bDeferAdvance = false, bool bGrouped = false,
		Prepare Enqueue = nullptr, Available CanPublish = nullptr, int32 AdvanceCount = 1, int32 VisibleLimit = 8) const
	{
		enum class EBand : uint8 { Near, Visible, Advance, Distant, Shoulder };
		struct FRequest
		{
			FIntPoint Cell;
			EBand Band;
			double Score;
			int32 VisibleCells;

			bool operator<(const FRequest& Other) const
			{
				return Band != Other.Band ? Band < Other.Band : Score < Other.Score;
			}
		};
		TArray<FRequest, TInlineAllocator<64>> Missing;
		TMap<FIntPoint, int32, TInlineSetAllocator<64>> Groups;
		int32 Pending = 0;
		Visit([&](FIntPoint Cell, double D)
		{
			if (Ready(Cell)) return;
			const bool bVisible = D <= DrawSq;
			if (bDeferAdvance && !bVisible) return;
			Pending += bVisible;
			EBand Band = bVisible ? (D <= CellCm * CellCm ? EBand::Near : EBand::Visible)
				: (BeyondOldLead(Cell) ? EBand::Distant : EBand::Advance);
			// Favour the view on a cold arrival. Once the disc is full, lead the pawn even
			// when strafing or running away from the camera.
			const FVector2D Target = bVisible ? Eye + Forward * (bGrouped ? 2. * CellCm : CellCm) : Ahead;
			const FVector2D Delta = Box(Cell).GetCenter() - Target;
			// Fill the centre of the forward corridor before its outer edges.
			// This never promotes speculative work over the one-cell buffer.
			if (Band == EBand::Distant)
			{
				// Prioritize one continuous line of intersected cells. On
				// an exact edge pick one side, so parallel rows do not
				// double the time to cover a short, straight run.
				const double Side = FVector2D::CrossProduct(Direction, Delta);
				const double Reach = .5 * CellCm * (FMath::Abs(Direction.X) + FMath::Abs(Direction.Y));
				if (Side <= -Reach || Side > Reach) Band = EBand::Shoulder;
			}
			FRequest Request{Cell, Band, Delta.SizeSquared(), int32(bVisible)};
			if (bGrouped)
			{
				// Only sort, enqueue and poll once per actual render batch.
				// Retain the best child priority and count all missing siblings.
				const FIntPoint Key = FDinkGrassBatch::Origin(Cell);
				if (const int32* Index = Groups.Find(Key))
				{
					FRequest& Previous = Missing[*Index];
					const int32 Total = Previous.VisibleCells + Request.VisibleCells;
					if (Request < Previous) Previous = Request;
					Previous.VisibleCells = Total;
					return;
				}
				Groups.Add(Key, Missing.Num());
			}
			Missing.Add(Request);
		});
		Missing.Sort();
		// Start the closest jobs before handling the mandatory foreground.
		// The publication pass can skip an unfinished group without waiting.
		if constexpr (!std::is_same_v<Prepare, std::nullptr_t>)
		{
			TArray<FIntPoint, TInlineAllocator<64>> Scheduled;
			for (const FRequest& Request : Missing)
				Scheduled.Add(bGrouped ? FDinkGrassBatch::Origin(Request.Cell) : Request.Cell);
			Enqueue(TConstArrayView<FIntPoint>(Scheduled));
		}
		int32 Built = 0;
		for (const FRequest& Request : Missing)
		{
			// Visible work also counts towards the speculative limit.
			if (Request.Band >= EBand::Advance && Built >= AdvanceCount && Ahead != Eye) break;
			// Always make progress. Only the immediate foreground can overrun the deadline.
			const int32 Limit = bDeferAdvance ? VisibleLimit : 8;
			if (!(bForceNear && Request.Band == EBand::Near) && Built && (Built >= Limit || OutOfTime())) break;
			if constexpr (!std::is_same_v<Available, std::nullptr_t>)
			{
				const FIntPoint Key = bGrouped ? FDinkGrassBatch::Origin(Request.Cell) : Request.Cell;
				if (!(bForceNear && Request.Band == EBand::Near) && !CanPublish(Key)) continue;
			}
			Build(Request.Cell);
			++Built;
			Pending -= Request.VisibleCells;
		}
		return Pending;
	}

private:
	FBox2D Box(FIntPoint Cell) const
	{
		const FVector2D Min(Cell.X * CellCm, Cell.Y * CellCm);
		return FBox2D(Min, Min + FVector2D(CellCm));
	}

	// Only count the new reach after excluding every earlier disc. A
	// diagonal path can touch either of the last two old discs at a corner.
	bool BeyondPatchPair(FIntPoint Cell, int32 First) const
	{
		const FBox2D Bounds = Box(Cell);
		const double R2 = FMath::Square(3. * CellCm);
		return Bounds.ComputeSquaredDistanceToPoint(Patches[First]) > R2 &&
			Bounds.ComputeSquaredDistanceToPoint(Patches[First + 1]) > R2;
	}

	bool InPatch(const FBox2D& Bounds, double RadiusCells) const
	{
		// A diagonal journey leaves most of the search rectangle outside
		// the path. Reject only boxes beyond the strip, including corners.
		const FVector2D Half = Bounds.GetExtent();
		const double Side = FMath::Abs(FVector2D::CrossProduct(Direction, Bounds.GetCenter() - Eye));
		if (Side > RadiusCells * CellCm + FMath::Abs(Direction.X) * Half.Y + FMath::Abs(Direction.Y) * Half.X + .001) return false;
		const double RadiusSq = FMath::Square(RadiusCells * CellCm);
		for (const FVector2D& Centre : Patches)
			if (Bounds.ComputeSquaredDistanceToPoint(Centre) <= RadiusSq) return true;
		return false;
	}

	FVector2D Direction = FVector2D::ZeroVector;
	FVector2D Patches[PatchCount]{};
	FBox2D Search;
	bool bExtended;
	const FVector2D Eye, Ahead;
	const double CellCm, DrawSq, PrefetchSq, KeepSq;
};

/** Range for sparse details. Let the plants finish shrinking before
 * per-instance culling. Ground-cover materials have their own closer fade. */
struct FDinkDetailFade
{
	explicit FDinkDetailFade(float RangeCm) : EndCm(RangeCm - 100.f) {}
	const float EndCm;

	// Only a fully enabled scatter material collapses every vertex to the
	// pivot. Leave a metre for the difference between mesh centre and pivot.
	static float TurfCullCm(float OldRange, float Fade, float End)
	{
		return FMath::IsFinite(Fade) && Fade >= 1.f && FMath::IsFinite(End) && End > 0.f ? FMath::Min(OldRange, End + 100.f) : OldRange;
	}

	// The wind shader staggers plants across this band by per-instance seed.
	float ShaderStartCm() const { return EndCm * .5f; }

	// Non-wind meshes keep their original size until the last eight metres.
	float Scale(double DistanceSq) const
	{
		const double Start = FMath::Max(0., double(EndCm) - 800.);
		if (DistanceSq <= Start * Start) return 1.f;
		// A singular transform would invalidate normals and bounds.
		if (DistanceSq >= FMath::Square(double(EndCm))) return .001f;
		return FMath::Lerp(1.f, .001f, float(FMath::SmoothStep(Start, double(EndCm), FMath::Sqrt(DistanceSq))));
	}
};

/** Conservative broad phase for the bilinearly sampled meadow mask. A texel
 * contributes up to one grid spacing either side of its centre. The four
 * corners of that padded rectangle also bound its bilinear world projection. */
struct FDinkGrassCoverIndex
{
	TSet<FIntPoint> Meadow;
	TMap<FIntPoint, uint64> Edge;
	static constexpr double ProbeCm = 160.;

	static void Include(TSet<FIntPoint>& Cells, double Size, const FBox2D& Box)
	{
		const int32 LastX = FMath::FloorToInt32(Box.Max.X / Size);
		const int32 LastY = FMath::FloorToInt32(Box.Max.Y / Size);
		for (int32 Y = FMath::FloorToInt32(Box.Min.Y / Size); Y <= LastY; ++Y)
			for (int32 X = FMath::FloorToInt32(Box.Min.X / Size); X <= LastX; ++X)
				Cells.Add(FIntPoint(X, Y));
	}

	// One bit per eighth of a planting cell on each axis. Only skip the
	// eight mask lookups where every possible probe stays off a low texel.
	static bool NeedsProbe(uint64 Bits, FVector2D Local, double Size)
	{
		const int32 X = FMath::Clamp(int32(Local.X * 8. / Size), 0, 7);
		const int32 Y = FMath::Clamp(int32(Local.Y * 8. / Size), 0, 7);
		return (Bits & (uint64(1) << (X + 8 * Y))) != 0;
	}

	void IncludeEdge(double Size, const FBox2D& Box)
	{
		const int32 LastX = FMath::FloorToInt32(Box.Max.X / Size);
		const int32 LastY = FMath::FloorToInt32(Box.Max.Y / Size);
		for (int32 Y = FMath::FloorToInt32(Box.Min.Y / Size); Y <= LastY; ++Y)
			for (int32 X = FMath::FloorToInt32(Box.Min.X / Size); X <= LastX; ++X)
			{
				const FVector2D Origin(X * Size, Y * Size);
				const auto Low = (Box.Min - Origin) * (8. / Size);
				const auto High = (Box.Max - Origin) * (8. / Size);
				const int32 Left = FMath::Clamp(int32(Low.X), 0, 7);
				const int32 Right = FMath::Clamp(int32(High.X), 0, 7);
				const uint64 Row = ((uint64(1) << (Right - Left + 1)) - 1) << Left;
				uint64& Bits = Edge.FindOrAdd(FIntPoint(X, Y));
				for (int32 J = FMath::Clamp(int32(Low.Y), 0, 7); J <= FMath::Clamp(int32(High.Y), 0, 7); ++J)
					Bits |= Row << (8 * J);
			}
	}

	template<typename Project>
	void AddMask(double Size, TConstArrayView<uint8> Mask, int32 W, int32 H, float Minimum, Project&& WorldXY)
	{
		// Work in small blocks to keep startup cheap. False positives only cost
		// the usual per-point test. Include both screens along a shared edge.
		constexpr int32 Block = 4;
		for (int32 Y = 0; Y < H; Y += Block)
			for (int32 X = 0; X < W; X += Block)
			{
				const int32 Right = FMath::Min(X + Block, W), Bottom = FMath::Min(Y + Block, H);
				uint8 High = 0;
				int32 LeftEdge = Right, RightEdge = X, TopEdge = Bottom, BottomEdge = Y;
				for (int32 J = Y; J < Bottom; ++J)
					for (int32 I = X; I < Right; ++I)
					{
						const uint8 Value = Mask[J * W + I];
						if (Value / 255.f <= Minimum + .0001f)
						{
							LeftEdge = FMath::Min(LeftEdge, I);
							RightEdge = FMath::Max(RightEdge, I + 1);
							TopEdge = FMath::Min(TopEdge, J);
							BottomEdge = J + 1;
						}
						High = FMath::Max(High, Value);
					}
				auto Bounds = [&](int32 L, int32 T, int32 R, int32 B)
				{
					FBox2D Box(ForceInit);
					for (double U : {FMath::Max(0., L - .5), FMath::Min(double(W), R + .5)})
						for (double V : {FMath::Max(0., T - .5), FMath::Min(double(H), B + .5)})
							Box += WorldXY(600. * U / W, 400. * V / H);
					return Box;
				};
				// Include threshold jitter, plus a centimetre for projection roundoff.
				if (High / 255.f >= Minimum - .2501f) Include(Meadow, Size, Bounds(X, Y, Right, Bottom).ExpandBy(1.));
				if (LeftEdge < RightEdge)
					IncludeEdge(Size, Bounds(LeftEdge, TopEdge, RightEdge, BottomEdge).ExpandBy(ProbeCm + 1.));
			}
	}
};

/** Repeated mask samples on the same quad. In its affine basis the bilinear
 * map is X = U + A*U*V, Y = V + B*U*V. Solve for U with the stable quadratic
 * root. Keep the general layout solver for seams and heavily distorted quads. */
struct FDinkGrassProjection
{
	void Init(const FDinkScreenCorners& C)
	{
		Origin = C.NW * DinkLayout::CentimetresPerMetre;
		const auto East = (C.NE - C.NW) * DinkLayout::CentimetresPerMetre;
		const auto South = (C.SW - C.NW) * DinkLayout::CentimetresPerMetre;
		const auto Twist = (C.SE - C.SW - C.NE + C.NW) * DinkLayout::CentimetresPerMetre;
		const double Det = East.X * South.Y - East.Y * South.X;
		bValid = false;
		if (FMath::Abs(Det) < 1.) return;
		RowX = FVector2D(South.Y, -South.X) / Det;
		RowY = FVector2D(-East.Y, East.X) / Det;
		A = RowX | Twist;
		B = RowY | Twist;
		bValid = FMath::Abs(A) < .25 && FMath::Abs(B) < .25;
	}

	bool Sample(const FVector2D& At, double& MapX, double& MapY) const
	{
		if (!bValid) return false;
		const auto Delta = At - Origin;
		const double X = RowX | Delta, Y = RowY | Delta;
		const double Linear = 1. + A * Y - B * X;
		const double Discriminant = Linear * Linear + 4. * B * X;
		if (Discriminant <= 0.) return false;
		const double U = 2. * X / (Linear + FMath::Sqrt(Discriminant));
		const double V = Y / (1. + B * U);
		if (!(U > 1.e-7 && U < 1. - 1.e-7 && V > 1.e-7 && V < 1. - 1.e-7)) return false;
		MapX = U * DinkLayout::ScreenWidthPx;
		MapY = V * DinkLayout::ScreenHeightPx;
		return true;
	}
private:
	FVector2D Origin = FVector2D::ZeroVector, RowX = FVector2D::ZeroVector, RowY = FVector2D::ZeroVector;
	double A = 0., B = 0.;
	bool bValid = false;
};
